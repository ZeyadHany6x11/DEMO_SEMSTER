export type AnswerRoute =
  "structured" | "hybrid" | "agentic" | "student_record" | "identity" | "conversation" | "none" | "unknown";

export type AnswerBasis = "documents" | "record" | "both" | "none";

export type SourceKind =
  "course" | "study_plan" | "requirement" | "programme_note" | "student_record";

export type AnswerSource = {
  id: string;
  kind: SourceKind;
  title: string;
  programme?: string;
  code?: string;
  level?: string | number;
  semester?: string | number;
  snippet?: string;
  reference?: string;
};

export type AnswerMeta = {
  route: AnswerRoute;
  basis: AnswerBasis;
  latency_ms: number;
  warnings: string[];
  sources: AnswerSource[];
};

export const EMPTY_META: AnswerMeta = {
  route: "none",
  basis: "none",
  latency_ms: 0,
  warnings: [],
  sources: [],
};

export function normaliseMeta(input: unknown): AnswerMeta {
  if (!input || typeof input !== "object") return EMPTY_META;
  const m = input as Partial<AnswerMeta>;
  return {
    route: ["structured", "hybrid", "agentic", "student_record", "identity", "conversation", "none", "unknown"].includes(
      String(m.route),
    )
      ? (m.route as AnswerRoute)
      : "none",
    basis: ["documents", "record", "both", "none"].includes(String(m.basis))
      ? (m.basis as AnswerBasis)
      : "none",
    latency_ms: typeof m.latency_ms === "number" ? m.latency_ms : 0,
    warnings: Array.isArray(m.warnings) ? m.warnings.filter((w) => typeof w === "string") : [],
    sources: Array.isArray(m.sources) ? (m.sources as AnswerSource[]) : [],
  };
}
