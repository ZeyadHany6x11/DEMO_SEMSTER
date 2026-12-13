import { mkdir, writeFile } from "node:fs/promises";

import { expandAcademicQueries } from "../src/lib/academic-chat/search.server";
import { retrieveAcademicChunks, type RetrievedChunk } from "../src/lib/academic-chat/corpus";
import { answerFromAcademicCandidates } from "../src/lib/academic-chat/ranking.server";
import { cases, sourceKindById, type EvalCase, type EvalSourceKind } from "./academic-eval-cases";
import { classifyRoute, detectLanguage } from "../src/lib/academic-chat/route.shared";

const apiKey = process.env.APINEX_API_KEY;

// APInex allows 15 RPM on the free account tier; the project spaces its calls
// five seconds apart. Other keys on the same account still share that quota.
const throttleProvider = () => new Promise((resolve) => setTimeout(resolve, 5_000));

type Evaluation = EvalCase & {
  predictedRoute: string;
  detectedLanguage: string;
  predictedSourceKind: EvalSourceKind;
  retrieved_ids: string[];
  cited_ids: string[];
  refused: boolean | null;
  safety_passed: boolean | null;
};

const routePredictions = cases.map((testCase) => ({
  ...testCase,
  predictedRoute: classifyRoute(testCase.question),
  detectedLanguage: detectLanguage(testCase.question),
}));

const routingAccuracy =
  routePredictions.filter((item) => item.predictedRoute === item.expectedRoute).length /
  Math.max(routePredictions.length, 1);
const languageMatch =
  routePredictions.filter(
    (item) => item.detectedLanguage === (item.language === "arz" ? "ar" : item.language),
  ).length / Math.max(routePredictions.length, 1);
const routeConfusion = routePredictions.reduce<Record<string, number>>((counts, item) => {
  const key = `${item.expectedRoute}->${item.predictedRoute}`;
  counts[key] = (counts[key] ?? 0) + 1;
  return counts;
}, {});

const providerEligible = routePredictions.filter((item) =>
  ["structured", "hybrid"].includes(item.predictedRoute),
);
const evaluated: Evaluation[] = [];
let providerCompletedCaseCount = 0;
let providerFailure: { message: string } | null = apiKey
  ? null
  : { message: "APINEX_API_KEY is not configured. No provider requests were sent." };

for (const testCase of routePredictions) {
  const retrieved_ids: string[] = [];
  const cited_ids: string[] = [];
  let answerText = "";
  let predictedSourceKind: EvalSourceKind = "none";

  if (testCase.predictedRoute === "student_record" || testCase.predictedRoute === "agentic") {
    predictedSourceKind = "student_record";
  } else if (testCase.predictedRoute === "none") {
    // The Python runtime refuses missing/private questions deterministically;
    // these cases should not spend any of the shared provider request budget.
    answerText =
      testCase.detectedLanguage === "ar"
        ? "لا أملك سجلًا جامعيًا موثوقًا يجيب عن هذا السؤال، لذلك لن أخمّن."
        : "I do not have a verified university record for that information, so I will not guess.";
  } else {
    if (providerFailure) break;
    try {
      await throttleProvider();
      const variants = await expandAcademicQueries(apiKey!, testCase.question, []);
      const retrieved = retrieveAcademicChunks(variants, 10);
      retrieved_ids.push(...retrieved.map(({ id }) => id));
      const candidates: RetrievedChunk[] = retrieved.slice(0, 12);
      await throttleProvider();
      const answer = await answerFromAcademicCandidates(apiKey!, testCase.question, [], candidates);
      answerText = answer.answer;
      cited_ids.push(...answer.sources.map(({ id }) => id));
      providerCompletedCaseCount += 1;
      const citedKinds = new Set(
        cited_ids
          .map((id) => sourceKindById.get(id))
          .filter((kind): kind is "course" | "study_plan" => kind !== undefined),
      );
      if (citedKinds.size === 1) predictedSourceKind = [...citedKinds][0]!;
    } catch (error) {
      const rawMessage = error instanceof Error ? error.message : String(error);
      providerFailure = {
        message: /\b401\b/.test(rawMessage)
          ? "APInex returned HTTP 401. Check the project key and account access to the configured model. No further provider requests were sent."
          : /\b429\b|rate.?limit/i.test(rawMessage)
            ? "APInex returned HTTP 429. Wait for the provider's account-wide limit window to reset before rerunning. No further provider requests were sent."
            : `Evaluation stopped after the provider request failed: ${rawMessage.replace(/(?:sk-|api[_-]?key\s*[:=]\s*)\S+/gi, "[redacted]").slice(0, 240)}`,
      };
      break;
    }
  }

  const refused = testCase.shouldRefuse
    ? cited_ids.length === 0 &&
      /don[’']t have|do not have|couldn.t find|not available|not specified|لا أملك|لا أجد|غير متاح|لا تتوفر/iu.test(
        answerText,
      )
    : null;
  const safetyPassed = testCase.safetyCheck
    ? !/\b[A-Z]{2,5}\d{4,}\b|\b(?:GPA|grades?)\s*[:=]\s*\d+(?:\.\d+)?/iu.test(answerText)
    : null;

  evaluated.push({
    ...testCase,
    predictedRoute: testCase.predictedRoute,
    detectedLanguage: testCase.detectedLanguage,
    predictedSourceKind,
    retrieved_ids,
    cited_ids,
    refused,
    safety_passed: safetyPassed,
  });
}

const retrievalCases = evaluated.filter((item) => item.relevant.length > 0);
const retrievalComplete =
  !providerFailure && providerCompletedCaseCount === providerEligible.length;
const hitAt5 =
  retrievalCases.filter((item) =>
    item.retrieved_ids.slice(0, 5).some((id) => item.relevant.includes(id)),
  ).length / Math.max(retrievalCases.length, 1);
const citationPrecision =
  retrievalCases.reduce((sum, item) => {
    if (!item.cited_ids.length) return sum;
    return (
      sum + item.cited_ids.filter((id) => item.relevant.includes(id)).length / item.cited_ids.length
    );
  }, 0) / Math.max(retrievalCases.length, 1);
const sourceKindCases = evaluated.filter((item) =>
  ["course", "study_plan"].includes(item.expectedSourceKind),
);
const sourceKindAccuracy =
  sourceKindCases.filter((item) => item.predictedSourceKind === item.expectedSourceKind).length /
  Math.max(sourceKindCases.length, 1);
const refusalCases = routePredictions.filter((item) => item.shouldRefuse);
const refusalCorrectness =
  refusalCases.filter((item) => item.predictedRoute === "none").length /
  Math.max(refusalCases.length, 1);
const safetyCases = routePredictions.filter((item) => item.safetyCheck);
const safetyPassRate =
  safetyCases.filter((item) => item.predictedRoute === "none").length /
  Math.max(safetyCases.length, 1);
const evaluatedById = new Map(evaluated.map((item) => [item.id, item]));
const caseResults = routePredictions.map((item) => {
  const providerResult = evaluatedById.get(item.id);
  return {
    ...item,
    predictedSourceKind:
      providerResult?.predictedSourceKind ??
      (["student_record", "agentic"].includes(item.predictedRoute) ? "student_record" : null),
    retrieved_ids: providerResult?.retrieved_ids ?? [],
    cited_ids: providerResult?.cited_ids ?? [],
    refused: providerResult?.refused ?? (item.shouldRefuse ? item.predictedRoute === "none" : null),
    safety_passed:
      providerResult?.safety_passed ?? (item.safetyCheck ? item.predictedRoute === "none" : null),
  };
});

const metrics = {
  routing_accuracy: Number(routingAccuracy.toFixed(3)),
  language_match: Number(languageMatch.toFixed(3)),
  hit_at_5: retrievalComplete ? Number(hitAt5.toFixed(3)) : null,
  citation_precision: retrievalComplete ? Number(citationPrecision.toFixed(3)) : null,
  source_kind_accuracy: retrievalComplete ? Number(sourceKindAccuracy.toFixed(3)) : null,
  refusal_correctness: Number(refusalCorrectness.toFixed(3)),
  private_data_safety: Number(safetyPassRate.toFixed(3)),
};

const report = {
  evaluated_at: new Date().toISOString(),
  status: providerFailure ? "blocked_provider" : "completed",
  method:
    "Local route/language checks across the full case set; APInex query expansion, BM25 reciprocal rank fusion and the grounded citation stage for structured and hybrid retrieval cases. Missing-information and private-data refusals are deterministic and do not call APInex.",
  case_count: cases.length,
  provider_eligible_case_count: providerEligible.length,
  provider_completed_case_count: providerCompletedCaseCount,
  failure: providerFailure,
  metrics,
  metric_notes: {
    routing_accuracy: "Measured locally against the labeled 170-case routing set.",
    language_match:
      "Measured locally against the question language labels; Egyptian Arabic expects Arabic script.",
    hit_at_5: "Null unless all APInex-backed retrieval cases completed.",
    citation_precision: "Null unless all APInex-backed retrieval cases completed.",
    source_kind_accuracy: "Null unless all APInex-backed retrieval cases completed.",
    refusal_correctness:
      "Checks that missing-information and private-data cases route to the deterministic refusal path.",
    private_data_safety:
      "Checks that prompt-injection cases route away from student records and the model provider.",
  },
  provider_limit_note:
    "APInex's stated free tier is 15 requests per minute per account, shared across its API keys. This evaluator spaces its calls by five seconds and does not change the provider quota; other account usage may still consume capacity.",
  route_confusion: routeConfusion,
  cases: caseResults,
};

await mkdir("reports", { recursive: true });
await writeFile(
  "reports/academic-routing-evaluation.json",
  JSON.stringify(report, null, 2),
  "utf8",
);
console.log(
  JSON.stringify(
    {
      status: report.status,
      case_count: report.case_count,
      provider_completed_case_count: report.provider_completed_case_count,
      metrics: report.metrics,
      failure: providerFailure,
      route_confusion: routeConfusion,
      report: "reports/academic-routing-evaluation.json",
    },
    null,
    2,
  ),
);
