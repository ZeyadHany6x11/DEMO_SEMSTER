import type { StudyExamQuestion, StudyQuizQuestion } from "./types";

/** Deterministic grading helpers shared by interactive quiz and exam UI. */

export function normalizeAnswerText(value: string): string {
  return value
    .toLocaleLowerCase()
    .replace(/[’']/g, "")
    .replace(/[^\p{L}\p{N}\s-]/gu, " ")
    .replace(/\s+/g, " ")
    .trim();
}

function acceptedTextAnswers(expected: string): string[] {
  const normalized = normalizeAnswerText(expected);
  if (!normalized) return [];
  const variants = new Set<string>([normalized]);
  // Allow simple alternatives separated by "/" or "," when the model supplies them.
  for (const part of expected.split(/[/,;]/)) {
    const cleaned = normalizeAnswerText(part);
    if (cleaned) variants.add(cleaned);
  }
  return [...variants];
}

export function gradeQuizAnswer(
  question: StudyQuizQuestion,
  answer: number | string | null | undefined,
): boolean {
  if (answer === null || answer === undefined) return false;
  if (question.type === "multiple_choice" || question.type === "true_false") {
    return typeof answer === "number" && answer === question.answer_index;
  }
  const expected = String(question.answer_index);
  if (typeof answer !== "string") return false;
  const actual = normalizeAnswerText(answer);
  if (!actual) return false;
  return acceptedTextAnswers(expected).includes(actual);
}

export type QuizQuestionResult = {
  id: string;
  correct: boolean;
  topic: string;
};

export function gradeQuiz(
  questions: StudyQuizQuestion[],
  answers: Record<string, number | string>,
): { results: QuizQuestionResult[]; correct: number; total: number; percent: number } {
  const results = questions.map((question) => ({
    id: question.id,
    correct: gradeQuizAnswer(question, answers[question.id]),
    topic: question.topic ?? "",
  }));
  const correct = results.filter((item) => item.correct).length;
  const total = questions.length;
  return {
    results,
    correct,
    total,
    percent: total ? Math.round((correct / total) * 100) : 0,
  };
}

export function gradeExamObjective(
  question: StudyExamQuestion,
  answer: number | string | null | undefined,
): boolean {
  if (answer === null || answer === undefined) return false;
  if (question.type === "multiple_choice" || question.type === "true_false") {
    return typeof answer === "number" && answer === question.answer_index;
  }
  const expected = question.answer || question.options[question.answer_index ?? -1] || "";
  if (!expected) return false;
  if (typeof answer !== "string") return false;
  const actual = normalizeAnswerText(answer);
  return actual.length > 0 && acceptedTextAnswers(expected).includes(actual);
}
