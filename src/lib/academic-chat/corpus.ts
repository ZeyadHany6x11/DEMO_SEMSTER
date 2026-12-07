import dataScience from "./data/data-science.json";
import iotBigData from "./data/iot-big-data.json";
import machineIntelligence from "./data/machine-intelligence.json";
import studyPlans from "./data/study-plans.json";

type AcademicRecord = {
  id: string;
  page_content: string;
  metadata: Record<string, string | number | undefined> & {
    document_type?: string;
    program_name_en?: string;
    program_name_ar?: string;
    course_name_en?: string;
    course_name_ar?: string;
    course_code?: string;
    source_file?: string;
    source_pages?: string;
    level_en?: string;
    semester_en?: string;
  };
};

export type AcademicSource = {
  id: string;
  title: string;
  type: string;
  program: string;
  location: string;
  reference: string;
  snippet: string;
  content?: string;
};

export type RetrievedChunk = {
  id: string;
  text: string;
  source: AcademicSource;
  score: number;
};

const corpus = [
  ...(dataScience as AcademicRecord[]),
  ...(iotBigData as AcademicRecord[]),
  ...(machineIntelligence as AcademicRecord[]),
  ...(studyPlans as AcademicRecord[]),
];

const numberWords: Record<string, string> = {
  first: "1", one: "1", second: "2", two: "2", third: "3", three: "3", fourth: "4", four: "4",
  الاول: "1", الاولى: "1", واحد: "1", الواحد: "1",
  الثاني: "2", الثانية: "2", اثنين: "2", اثنان: "2",
  الثالث: "3", الثالثة: "3", ثلاثه: "3", ثلاثة: "3",
  الرابع: "4", الرابعة: "4", اربعه: "4", أربعة: "4",
};
const tokenize = (value: string) => (value.toLocaleLowerCase().normalize("NFKD").replace(/\p{M}/gu, "").replace(/[أإآ]/gu, "ا").match(/[\p{L}\p{N}]+/gu) ?? []).map((token) => numberWords[token] ?? token);
const normalizedText = (value: string) => value.toLocaleLowerCase().normalize("NFKD").replace(/\p{M}/gu, "").replace(/[أإآ]/gu, "ا");
const stopWords = new Set(["a", "an", "and", "are", "as", "at", "about", "be", "by", "can", "course", "courses", "describe", "for", "from", "give", "i", "in", "is", "it", "me", "of", "on", "or", "please", "semester", "show", "tell", "that", "the", "their", "this", "to", "what", "which", "with"]);
const programLabels: Record<string, string> = {
  data_science: "Data Science Program",
  iot_big_data: "Internet of Things and Big Data Analytics",
  machine_intelligence: "Machine Intelligence Program",
};
const documents = corpus.map((record) => {
  const meta = record.metadata;
  const text = record.page_content.trim();
  const program = String(meta.program_name_en ?? (typeof meta["program_id"] === "string" ? programLabels[meta["program_id"]] : undefined) ?? meta["program_id"] ?? "Academic programs");
  const docType = meta.document_type ?? "academic record";
  const title = docType === "study_plan"
    ? `${program} · ${meta.level_en ?? "Study plan"} · ${meta.semester_en ?? "Semester"}`
    : docType === "course"
      ? `${meta.course_code ?? "Course"} · ${meta.course_name_en ?? "Course details"}`
      : `${program} · ${meta["section_en"] ?? meta["section_ar"] ?? (docType === "program_overview" ? "Program overview" : "Program information")}`;
  const tokens = tokenize(`${title} ${meta.program_name_en ?? ""} ${meta.program_name_ar ?? ""} ${text}`);
  const frequencies = new Map<string, number>();
  for (const token of tokens) frequencies.set(token, (frequencies.get(token) ?? 0) + 1);
  const sourceFile = String(meta.source_file ?? "Academic data");
  const sourcePages = meta.source_pages ? `Pages ${meta.source_pages}` : "Academic plan record";
  return {
    id: record.id,
    text,
    frequencies,
    length: tokens.length,
    source: {
      id: record.id,
      title,
      type: docType === "study_plan" ? "Study plan" : docType === "course" ? "Course record" : docType.replaceAll("_", " "),
      program,
      location: sourcePages,
      reference: sourceFile,
      snippet: text.length > 420 ? `${text.slice(0, 417).trimEnd()}…` : text,
      content: text,
    } satisfies AcademicSource,
    record,
  };
});
const documentFrequency = new Map<string, number>();
for (const document of documents) {
  for (const token of document.frequencies.keys()) documentFrequency.set(token, (documentFrequency.get(token) ?? 0) + 1);
}
const averageLength = documents.reduce((sum, document) => sum + document.length, 0) / documents.length;

/** Atomic JSON records stay intact. Multiple LLM-generated queries are fused with reciprocal rank fusion. */
export function retrieveAcademicChunks(queries: string[], limit = 12): RetrievedChunk[] {
  const fusedScores = new Map<string, number>();
  const byId = new Map(documents.map((document) => [document.id, document]));
  const originalQuery = queries[0] ?? "";
  const originalCanonical = normalizedText(originalQuery);
  const originalNumbers = new Set(tokenize(originalQuery).filter((term) => /^[1-4]$/u.test(term)));
  const originalPlanIntent = /study plan|curriculum|schedule|semester|term|level|year|الخطة|الفصل|المستوى|السنة/iu.test(originalCanonical);
  const originalCourseIntent = /course|class|credit|description|prerequisite|what course|which course|مقرر|مادة|ساعات/iu.test(originalCanonical);
  const originalLevelIntent = /level|year|المستوى|السنة|عام/iu.test(originalCanonical);
  const originalSemesterIntent = /semester|term|الفصل|ترم/iu.test(originalCanonical);
  const originalProgram = originalCanonical.includes("data science") || originalCanonical.includes("علوم البيانات")
    ? "data_science"
    : originalCanonical.includes("internet of things") || originalCanonical.includes("iot") || originalCanonical.includes("big data") || originalCanonical.includes("انترنت الاشياء")
      ? "iot_big_data"
      : originalCanonical.includes("machine intelligence") || originalCanonical.includes("ذكاء الالة")
        ? "machine_intelligence"
        : undefined;

  for (const [queryIndex, query] of queries.entries()) {
    const terms = [...new Set(tokenize(query).filter((term) => !stopWords.has(term)))];
    if (!terms.length) continue;
    const normalizedQuery = query.toLocaleLowerCase();
    const ranked = documents.map((document) => {
      let score = 0;
      for (const term of terms) {
        const frequency = document.frequencies.get(term) ?? 0;
        if (!frequency) continue;
        const df = documentFrequency.get(term) ?? 0;
        const idf = Math.log(1 + (documents.length - df + 0.5) / (df + 0.5));
        const k1 = 1.35;
        const b = 0.72;
        score += idf * ((frequency * (k1 + 1)) / (frequency + k1 * (1 - b + b * document.length / averageLength)));
      }
      const code = document.record.metadata.course_code;
      if (typeof code === "string" && normalizedQuery.includes(code.toLocaleLowerCase())) score += 8;
      const englishName = document.record.metadata.course_name_en;
      if (typeof englishName === "string" && normalizedQuery.includes(englishName.toLocaleLowerCase())) score += 5;
      if (document.record.metadata.document_type === "study_plan") {
        const meta = document.record.metadata;
        if (originalPlanIntent) {
          score += 1.5;
          if (originalProgram && meta["program_id"] === originalProgram) score += 4;
          if (originalLevelIntent && typeof meta["level"] === "number" && originalNumbers.has(String(meta["level"]))) score += 4;
          if (originalSemesterIntent && typeof meta["semester"] === "number" && originalNumbers.has(String(meta["semester"]))) score += 4;
        }
      }
      if (document.record.metadata.document_type === "course" && originalCourseIntent) {
        if (originalProgram && document.record.metadata["program_id"] === originalProgram) score += 3;
      }
      return { id: document.id, score };
    }).filter((item) => item.score > 0).sort((a, b) => b.score - a.score);

    ranked.forEach(({ id }, rank) => {
      const queryWeight = queryIndex === 0 ? 1.25 : 1;
      fusedScores.set(id, (fusedScores.get(id) ?? 0) + queryWeight / (60 + rank + 1));
    });
  }

  return [...fusedScores.entries()]
    .map(([id, score]) => {
      const document = byId.get(id)!;
      return { id, text: document.text, source: document.source, score };
    })
    .sort((a, b) => b.score - a.score)
    .slice(0, limit);
}

export function getAcademicSourceById(id: string): AcademicSource | undefined {
  return documents.find((document) => document.id === id)?.source;
}

export const ACADEMIC_CORPUS_STATS = {
  records: corpus.length,
  courses: corpus.filter((record) => record.metadata.document_type === "course").length,
  studyPlans: corpus.filter((record) => record.metadata.document_type === "study_plan").length,
};
