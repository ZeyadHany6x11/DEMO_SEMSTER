import { useEffect, useState } from "react";
import { Check, ClipboardList, Eye, Loader2 } from "lucide-react";
import { gradeExamObjective } from "@/lib/study-agent/grading";
import {
  evaluateExam as evaluateExamApi,
  getLatestAttempt,
  StudyApiError,
} from "@/lib/study-agent/api";
import type {
  StudyArtifact,
  StudyAttempt,
  StudyExamQuestionResult,
  StudyExamResult,
} from "@/lib/study-agent/types";
import { cn } from "@/lib/utils";
import { StudyBadge } from "./shared";

function optionLetter(index: number): string {
  return String.fromCharCode(65 + index);
}

export function StudyExamCard({ artifact }: { artifact: StudyArtifact }) {
  const sections = artifact.metadata.sections ?? [];
  const duration = artifact.metadata.duration_minutes;
  const totalMarks = artifact.metadata.total_marks;
  const instructions =
    artifact.metadata.instructions ?? "Answer all questions. Show your work where needed.";
  const isSample = artifact.sample === true;

  const [choices, setChoices] = useState<Record<string, number>>({});
  const [checked, setChecked] = useState<Record<string, boolean>>({});
  const [revealed, setRevealed] = useState<Record<string, boolean>>({});
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [evaluation, setEvaluation] = useState<StudyAttempt | null>(null);
  const [evaluating, setEvaluating] = useState(false);
  const [evalError, setEvalError] = useState<string | null>(null);

  useEffect(() => {
    setChoices({});
    setChecked({});
    setRevealed({});
    setDrafts({});
    setEvaluation(null);
    setEvaluating(false);
    setEvalError(null);
  }, [artifact.id]);

  useEffect(() => {
    if (isSample) return;
    let cancelled = false;
    getLatestAttempt(artifact.id, "exam")
      .then((saved) => {
        if (cancelled) return;
        const nextChoices: Record<string, number> = {};
        const nextDrafts: Record<string, string> = {};
        for (const [key, value] of Object.entries(saved.answers ?? {})) {
          if (typeof value === "number") nextChoices[key] = value;
          else if (typeof value === "string") nextDrafts[key] = value;
        }
        setChoices(nextChoices);
        setDrafts(nextDrafts);
        setEvaluation(saved);
      })
      .catch((error: unknown) => {
        // A missing saved attempt must never block working on the exam.
        if (error instanceof StudyApiError && error.status === 404) return;
      });
    return () => {
      cancelled = true;
    };
  }, [artifact.id, isSample]);

  if (!sections.length) {
    return (
      <div className="rounded-2xl border border-border/70 bg-muted/30 p-4 text-sm text-muted-foreground">
        This exam artifact does not contain any sections.
      </div>
    );
  }

  const questionCount = sections.reduce((sum, section) => sum + section.questions.length, 0);
  const answeredCount = sections.reduce((sum, section) => {
    let count = 0;
    for (const question of section.questions) {
      const objective = question.type === "multiple_choice" || question.type === "true_false";
      if (objective ? choices[question.id] !== undefined : Boolean(drafts[question.id]?.trim())) {
        count += 1;
      }
    }
    return sum + count;
  }, 0);

  const examResult = (evaluation?.result as StudyExamResult | undefined) ?? null;
  const resultById = new Map<string, StudyExamQuestionResult>();
  for (const item of examResult?.results ?? []) {
    resultById.set(item.id, item);
  }

  const submitEvaluation = async () => {
    if (evaluating || answeredCount === 0) return;
    const answers: Record<string, number | string> = {};
    for (const section of sections) {
      for (const question of section.questions) {
        const objective = question.type === "multiple_choice" || question.type === "true_false";
        if (objective) {
          const choice = choices[question.id];
          if (choice !== undefined) answers[question.id] = choice;
        } else {
          const text = drafts[question.id]?.trim();
          if (text) answers[question.id] = text;
        }
      }
    }
    setEvaluating(true);
    setEvalError(null);
    try {
      const saved = await evaluateExamApi(artifact.id, answers);
      setEvaluation(saved);
    } catch (error) {
      setEvalError(
        error instanceof Error && error.message
          ? error.message
          : "The exam could not be evaluated by the Study Assistant backend.",
      );
    } finally {
      setEvaluating(false);
    }
  };

  return (
    <div className="space-y-4 rounded-2xl border border-border/70 bg-background/60 p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="grid h-9 w-9 place-items-center rounded-xl bg-accent text-accent-foreground">
            <ClipboardList className="h-4 w-4" />
          </span>
          <div>
            <p className="font-display text-base font-bold">{artifact.title}</p>
            <p className="text-xs text-muted-foreground">Exam paper · {questionCount} questions</p>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          {isSample ? <StudyBadge tone="warning">Sample preview exam</StudyBadge> : null}
          {typeof artifact.metadata.exam_kind === "string" ? (
            <StudyBadge tone="muted">
              {artifact.metadata.exam_kind === "final" ? "Final" : "Midterm"}
            </StudyBadge>
          ) : null}
          {typeof artifact.metadata.difficulty === "string" ? (
            <StudyBadge tone="muted">{artifact.metadata.difficulty}</StudyBadge>
          ) : null}
          <StudyBadge tone="muted">{totalMarks ?? "-"} marks</StudyBadge>
          <StudyBadge tone="muted">{duration ?? "-"} min</StudyBadge>
        </div>
      </div>

      <p className="rounded-xl bg-muted/50 px-3 py-2.5 text-sm leading-6 text-muted-foreground">
        {instructions}
      </p>

      {sections.map((section, sectionIndex) => (
        <section key={`${artifact.id}-section-${sectionIndex}`} className="space-y-2.5">
          <div className="flex items-center justify-between gap-2 border-b pb-1.5">
            <h4 className="text-sm font-bold">{section.title}</h4>
            <span className="text-xs font-semibold text-muted-foreground">
              {section.marks} marks
            </span>
          </div>
          {section.questions.map((question, questionIndex) => {
            const objective = question.type === "multiple_choice" || question.type === "true_false";
            const selected = choices[question.id];
            const isChecked = checked[question.id] === true;
            const isRevealed = revealed[question.id] === true;
            const correct = objective && isChecked ? gradeExamObjective(question, selected) : null;
            const evaluated = resultById.get(question.id);
            const number = `${sectionIndex + 1}.${questionIndex + 1}`;
            return (
              <div key={question.id} className="space-y-2 rounded-xl border border-border/70 bg-card p-3">
                <div className="flex items-start justify-between gap-2">
                  <p className="text-sm font-medium leading-6">
                    <span className="me-2 font-mono text-xs text-muted-foreground">{number}</span>
                    {question.prompt}
                  </p>
                  <StudyBadge tone="muted" className="shrink-0">
                    {question.marks} {question.marks === 1 ? "mark" : "marks"}
                  </StudyBadge>
                </div>

                {objective ? (
                  <>
                    <div
                      className="grid gap-1.5"
                      role="group"
                      aria-label={`Answer options for question ${number}`}
                    >
                      {question.options.map((option, optionIndex) => {
                        const picked = selected === optionIndex;
                        const correctOption = isChecked && optionIndex === question.answer_index;
                        const wrongPicked = isChecked && picked && !correctOption;
                        return (
                          <button
                            key={`${question.id}-${optionIndex}`}
                            type="button"
                            disabled={isChecked}
                            onClick={() =>
                              setChoices((previous) => ({
                                ...previous,
                                [question.id]: optionIndex,
                              }))
                            }
                            className={cn(
                              "flex items-start gap-2 rounded-lg border px-2.5 py-2 text-start text-sm transition",
                              correctOption
                                ? "border-success/50 bg-success-soft"
                                : wrongPicked
                                  ? "border-destructive/50 bg-destructive/10"
                                  : picked
                                    ? "border-primary bg-primary/5"
                                    : "hover:border-primary/40 hover:bg-muted/40",
                            )}
                          >
                            <span
                              className={cn(
                                "grid h-5 w-5 shrink-0 place-items-center rounded-md text-[11px] font-bold",
                                correctOption
                                  ? "bg-success text-white"
                                  : wrongPicked
                                    ? "bg-destructive text-white"
                                    : picked
                                      ? "bg-primary text-primary-foreground"
                                      : "bg-muted text-muted-foreground",
                              )}
                            >
                              {correctOption ? (
                                <Check className="h-3 w-3" />
                              ) : wrongPicked ? (
                                <span aria-hidden="true">×</span>
                              ) : (
                                optionLetter(optionIndex)
                              )}
                            </span>
                            {option}
                          </button>
                        );
                      })}
                    </div>
                    <div className="flex flex-wrap items-center gap-2">
                      <button
                        type="button"
                        disabled={selected === undefined || isChecked}
                        onClick={() =>
                          setChecked((previous) => ({ ...previous, [question.id]: true }))
                        }
                        className="rounded-lg bg-primary px-3 py-1.5 text-xs font-semibold text-primary-foreground transition hover:bg-primary/90 disabled:opacity-50"
                      >
                        Check answer
                      </button>
                      {isChecked && correct !== null ? (
                        <span
                          role="status"
                          className={cn(
                            "text-xs font-semibold",
                            correct ? "text-success" : "text-destructive",
                          )}
                        >
                          {correct ? "Correct" : "Incorrect"}
                          {!correct && typeof question.answer_index === "number"
                            ? ` - correct answer: ${optionLetter(question.answer_index)}`
                            : ""}
                        </span>
                      ) : null}
                    </div>
                  </>
                ) : (
                  <>
                    <textarea
                      value={drafts[question.id] ?? ""}
                      onChange={(event) =>
                        setDrafts((previous) => ({
                          ...previous,
                          [question.id]: event.target.value,
                        }))
                      }
                      rows={3}
                      placeholder={
                        isSample
                          ? "Write your answer for self-checking (not graded automatically)."
                          : "Write your answer. The Study Assistant evaluates it against the rubric."
                      }
                      className="w-full rounded-xl border bg-background px-3 py-2 text-sm leading-6 outline-none focus:border-primary focus:ring-4 focus:ring-primary/15"
                    />
                    <button
                      type="button"
                      onClick={() =>
                        setRevealed((previous) => ({
                          ...previous,
                          [question.id]: !previous[question.id],
                        }))
                      }
                      className="inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-semibold transition hover:bg-muted"
                    >
                      <Eye className="h-3.5 w-3.5" />
                      {isRevealed ? "Hide model answer & rubric" : "Show model answer & rubric"}
                    </button>
                  </>
                )}

                {(objective ? isChecked : isRevealed) ? (
                  <div className="space-y-1.5 rounded-lg bg-muted/50 p-2.5 text-xs leading-5">
                    <p>
                      <span className="font-semibold">Model answer: </span>
                      {question.answer ||
                        (typeof question.answer_index === "number"
                          ? (question.options[question.answer_index] ??
                            String(question.answer_index))
                          : String(question.answer_index ?? "-"))}
                    </p>
                    {question.rubric ? (
                      <p className="text-muted-foreground">
                        <span className="font-semibold text-foreground">
                          {isSample ? "Rubric (self-check): " : "Rubric: "}
                        </span>
                        {question.rubric}
                      </p>
                    ) : null}
                  </div>
                ) : null}

                {evaluated ? (
                  <div
                    className={cn(
                      "space-y-1 rounded-lg border p-2.5 text-xs leading-5",
                      evaluated.evaluated && evaluated.awarded !== null
                        ? "border-success/30 bg-success-soft/60"
                        : "border-warning/40 bg-warning/10",
                    )}
                  >
                    {evaluated.evaluated && evaluated.awarded !== null ? (
                      <p className="font-semibold">
                        Awarded {evaluated.awarded} / {evaluated.max_marks ?? question.marks} marks
                      </p>
                    ) : (
                      <p className="font-semibold">Not evaluated by the model</p>
                    )}
                    {evaluated.feedback ? <p>{evaluated.feedback}</p> : null}
                  </div>
                ) : null}
              </div>
            );
          })}
        </section>
      ))}

      {isSample ? (
        <p className="text-[11px] leading-5 text-muted-foreground">
          Sample preview exam: objective questions are checked in the browser for demonstration,
          and open questions show a model answer and rubric for self-assessment only.
        </p>
      ) : (
        <div className="space-y-3 rounded-2xl border border-border/70 bg-card p-3">
          {examResult ? (
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <p className="text-sm font-semibold">
                  {examResult.status === "completed"
                    ? "Exam evaluated and saved"
                    : "Partially evaluated and saved"}
                </p>
                <p className="text-xs text-muted-foreground">
                  {examResult.awarded_marks} / {examResult.total_marks} marks ·{" "}
                  {examResult.percent}%
                </p>
                {examResult.status !== "completed" && examResult.error ? (
                  <p className="mt-1 text-xs leading-5 text-destructive">{examResult.error}</p>
                ) : null}
              </div>
              <div className="flex flex-wrap gap-1.5">
                <StudyBadge tone={examResult.status === "completed" ? "success" : "warning"}>
                  {examResult.status === "completed" ? "Fully evaluated" : "Some answers pending"}
                </StudyBadge>
                <StudyBadge tone="success">Attempt saved</StudyBadge>
              </div>
            </div>
          ) : null}
          {evalError ? (
            <p
              role="alert"
              className="rounded-xl border border-destructive/30 bg-destructive/5 px-3 py-2 text-xs leading-5 text-destructive"
            >
              {evalError}
            </p>
          ) : null}
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="max-w-xl text-[11px] leading-5 text-muted-foreground">
              Objective questions are graded deterministically. Open answers are evaluated by the
              configured Qwen model against the model answer and rubric, and the attempt is saved to
              your account. If the model is unavailable, objective marks are still saved and the
              pending questions are reported.
            </p>
            <button
              type="button"
              disabled={evaluating || answeredCount === 0}
              onClick={() => void submitEvaluation()}
              className="inline-flex items-center gap-1.5 rounded-lg bg-primary px-3 py-1.5 text-xs font-semibold text-primary-foreground transition hover:bg-primary/90 disabled:opacity-50"
            >
              {evaluating ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : null}
              {evaluating
                ? "Evaluating..."
                : examResult
                  ? "Re-evaluate exam"
                  : "Evaluate exam"}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
