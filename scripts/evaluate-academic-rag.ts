import { mkdir } from "node:fs/promises";
import { expandAcademicQueries } from "../src/lib/academic-chat/search.server";
import { retrieveAcademicChunks, type RetrievedChunk } from "../src/lib/academic-chat/corpus";
import { answerFromAcademicCandidates } from "../src/lib/academic-chat/ranking.server";

const cases = [
  { id: "ds-level-1", question: "What does the first-year Data Science schedule include?", relevant: ["ds_data_science_level_1_semester_1", "ds_data_science_level_1_semester_2"] },
  { id: "iot-level-2-sem-2", question: "Which subjects are in the second semester for IoT and big data, level two?", relevant: ["iot_iot_big_data_level_2_semester_2"] },
  { id: "mi-level-2-sem-1", question: "Show courses for machine intelligence during the first semester of year two.", relevant: ["mi_machine_intelligence_level_2_semester_1"] },
  { id: "ds-course-cs111", question: "In Data Science, what is CS111 and how many credits does it carry?", relevant: ["ds_course_CS111"] },
  { id: "ds-discrete-math", question: "What course covers discrete mathematics for the Data Science program?", relevant: ["ds_course_MA112"] },
  { id: "mi-arabic-plan", question: "ما المقررات في الفصل الأول من المستوى الثاني لبرنامج ذكاء الآلة؟", relevant: ["mi_machine_intelligence_level_2_semester_1"] },
];
const key = process.env.APINEX_API_KEY;
if (!key) throw new Error("Set APINEX_API_KEY before running the RAG evaluation.");
const throttleProvider = () => new Promise((resolve) => setTimeout(resolve, 5000));

const evaluated = [];
for (const testCase of cases) {
  await throttleProvider();
  const variants = await expandAcademicQueries(key, testCase.question, []);
  const retrieved = retrieveAcademicChunks(variants, 10);
  const candidates: RetrievedChunk[] = retrieved.slice(0, 12);
  await throttleProvider();
  const answer = await answerFromAcademicCandidates(key, testCase.question, [], candidates);
  evaluated.push({
    ...testCase,
    expanded_queries: variants,
    retrieved_ids: retrieved.map(({ id }) => id),
    cited_ids: answer.sources.map(({ id }) => id),
  });
}

const ks = [3, 5, 10];
const metrics = Object.fromEntries(ks.map((k) => {
  const precision = evaluated.reduce((sum, item) => sum + item.retrieved_ids.slice(0, k).filter((id) => item.relevant.includes(id)).length / k, 0) / evaluated.length;
  const recall = evaluated.reduce((sum, item) => sum + item.retrieved_ids.slice(0, k).filter((id) => item.relevant.includes(id)).length / item.relevant.length, 0) / evaluated.length;
  const mrr = evaluated.reduce((sum, item) => {
    const rank = item.retrieved_ids.slice(0, k).findIndex((id) => item.relevant.includes(id));
    return sum + (rank < 0 ? 0 : 1 / (rank + 1));
  }, 0) / evaluated.length;
  const ndcg = evaluated.reduce((sum, item) => {
    const rank = item.retrieved_ids.slice(0, k).findIndex((id) => item.relevant.includes(id));
    return sum + (rank < 0 ? 0 : 1 / Math.log2(rank + 2));
  }, 0) / evaluated.length;
  return [`@${k}`, { precision: Number(precision.toFixed(3)), recall: Number(recall.toFixed(3)), mrr: Number(mrr.toFixed(3)), ndcg: Number(ndcg.toFixed(3)) }];
}));

const citationHits = evaluated.reduce((sum, item) => sum + item.cited_ids.filter((id) => item.relevant.includes(id)).length, 0);
const citationCount = evaluated.reduce((sum, item) => sum + item.cited_ids.length, 0);
const citationRelevant = evaluated.reduce((sum, item) => sum + item.relevant.length, 0);
const citationMrr = evaluated.reduce((sum, item) => {
  const rank = item.cited_ids.findIndex((id) => item.relevant.includes(id));
  return sum + (rank < 0 ? 0 : 1 / (rank + 1));
}, 0) / evaluated.length;
const citationMetrics = {
  precision: Number((citationCount ? citationHits / citationCount : 0).toFixed(3)),
  recall: Number((citationHits / citationRelevant).toFixed(3)),
  mrr: Number(citationMrr.toFixed(3)),
};

const report = {
  evaluated_at: new Date().toISOString(),
  method: "Human-labeled minimum sufficient source IDs; APInex query expansion + BM25 reciprocal rank fusion; same grounded answer/source-selection stage as the chatbot",
  query_count: cases.length,
  retrieval_metrics: metrics,
  cited_source_metrics: citationMetrics,
  poor_recall_examples: evaluated.filter((item) => item.retrieved_ids.slice(0, 10).every((id) => !item.relevant.includes(id))).map(({ id, question, relevant, retrieved_ids }) => ({ id, question, relevant, retrieved_ids })),
  cases: evaluated,
};
await mkdir("reports", { recursive: true });
await Bun.write("reports/academic-rag-evaluation.json", JSON.stringify(report, null, 2));
console.log(JSON.stringify({ retrieval_metrics: metrics, cited_source_metrics: citationMetrics, poor_recall_examples: report.poor_recall_examples, report: "reports/academic-rag-evaluation.json" }, null, 2));
