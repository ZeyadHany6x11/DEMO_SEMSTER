import { useEffect, useMemo, useState } from "react";
import { Check, CircleHelp, Loader2, RotateCcw, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { gradeQuiz, gradeQuizAnswer } from "@/lib/study-agent/grading";
import { getLatestAttempt, gradeQuiz as gradeQuizApi, StudyApiError } from "@/lib/study-agent/api";
import type {
  StudyArtifact,
  StudyAttempt,
  StudyQuizQuestion,
  StudyQuizResult,
} from "@/lib/study-agent/types";
import { cn } from "@/lib/utils";
import { ProgressRing, StudyBadge } from "./shared";

type Draft = number | string | null;

type DisplayResult = {
  results: Array<{ id: string; correct: boolean; topic?: string | undefined }>;
  correct: number;
  total: number;
  percent: number;
};

function optionLetter(index: number): string {
  return String.fromCharCode(65 + index);
}

export function StudyQuizCard({ artifact }: { artifact: StudyArtifact }) {
  const questions = useMemo<StudyQuizQuestion[]>(
    () => artifact.metadata.questions ?? [],
    [artifact.metadata.questions],
  );
  const isSample = artifact.sample === true;
  const [index, setIndex] = useState(0);
  const [draft, setDraft] = useState<Draft>(null);
  const [checked, setChecked] = useState(false);
  const [answers, setAnswers] = useState<Record<string, number | string>>({});
  const [finished, setFinished] = useState(false);
  const [attempt, setAttempt] = useState<StudyAttempt | null>(null);
  const [grading, setGrading] = useState(false);
  const [gradeError, setGradeError] = useState<string | null>(null);

  useEffect(() => {
    setIndex(0);
    setDraft(null);
    setChecked(false);
    setAnswers({});
    setFinished(false);
    setAttempt(null);
    setGrading(false);
    setGradeError(null);
  }, [artifact.id]);

  useEffect(() => {
    if (isSample) return;
    let cancelled = false;
    getLatestAttempt(artifact.id, "quiz")
      .then((saved) => {
        if (cancelled) return;
        const restored: Record<string, number | string> = {};
        for (const [key, value] of Object.entries(saved.answers ?? {})) {
          if (value !== null && value !== undefined) restored[key] = value;
        }
        setAnswers(restored);
        setAttempt(saved);
        setFinished(true);
      })
      .catch((error: unknown) => {
        // A missing saved attempt must never block taking the quiz.
        if (error instanceof StudyApiError && error.status === 404) return;
      });
    return () => {
      cancelled = true;
    };
  }, [artifact.id, isSample]);

  if (!questions.length) {
    return (
      <div className="rounded-2xl border border-border/70 bg-muted/30 p-4 text-sm text-muted-foreground">
        This quiz artifact does not contain any questions.
      </div>
    );
  }

  const total = questions.length;
  const current = questions[Math.min(index, total - 1)];

  if (!current) return null;

  const isObjective = current.type === "multiple_choice" || current.type === "true_false";
  const canSubmit = isObjective
    ? typeof draft === "number"
    : typeof draft === "string" && draft.trim().length > 0;
  const isCorrect = checked ? gradeQuizAnswer(current, draft) : false;

  const submit = () => {
    if (!canSubmit || checked) return;
    setAnswers((previous) => ({ ...previous, [current.id]: draft as number | string }));
    setChecked(true);
  };

  const runBackendGrade = async (finalAnswers: Record<string, number | string>) => {
    setGrading(true);
    setGradeError(null);
    try {
      const saved = await gradeQuizApi(artifact.id, finalAnswers);
      setAttempt(saved);
    } catch (error) {
      setGradeError(
        error instanceof Error && error.message
          ? error.message
          : "The quiz could not be graded by the Study Assistant backend.",
      );
    } finally {
      setGrading(false);
    }
  };

  const next = () => {
    if (index + 1 >= total) {
      const finalAnswers = { ...answers, [current.id]: draft as number | string };
      setAnswers(finalAnswers);
      setFinished(true);
      if (!isSample) void runBackendGrade(finalAnswers);
      return;
    }
    setIndex(index + 1);
    setDraft(null);
    setChecked(false);
  };

  const restart = () => {
    setIndex(0);
    setDraft(null);
    setChecked(false);
    setAnswers({});
    setFinished(false);
    setAttempt(null);
    setGrading(false);
    setGradeError(null);
  };

  if (finished) {
    if (!isSample && grading) {
      return (
        <div className="flex items-center gap-3 rounded-2xl border border-border/70 bg-background/60 p-4 text-sm text-muted-foreground">
          <Loader2 className="h-4 w-4 animate-spin text-primary" />
          Grading your answers and saving the attempt...
        </div>
      );
    }
    if (!isSample && !attempt && gradeError) {
      return (
        <div className="space-y-3 rounded-2xl border border-destructive/30 bg-destructive/5 p-4">
          <p className="text-sm font-semibold text-destructive">Grading failed</p>
          <p className="text-xs leading-5 text-muted-foreground">{gradeError}</p>
          <div className="flex flex-wrap gap-2">
            <Button
              type="button"
              size="sm"
              onClick={() => void runBackendGrade(answers)}
              className="gap-2"
            >
              <RotateCcw className="h-3.5 w-3.5" /> Try grading again
            </Button>
            <Button type="button" size="sm" variant="outline" onClick={restart}>
              Restart quiz
            </Button>
          </div>
        </div>
      );
    }

    const result: DisplayResult = isSample
      ? gradeQuiz(questions, answers)
      : (() => {
          const backend = attempt?.result as StudyQuizResult | undefined;
          return {
            results: (backend?.results ?? []).map((item) => ({
              id: item.id,
              correct: Boolean(item.correct),
              topic: item.topic,
            })),
            correct: backend?.correct ?? 0,
            total: backend?.total ?? total,
            percent: backend?.percent ?? 0,
          };
        })();
    const topics = new Map<string, { correct: number; total: number }>();
    for (const item of result.results) {
      const topic = item.topic || "General";
      const entry = topics.get(topic) ?? { correct: 0, total: 0 };
      entry.total += 1;
      if (item.correct) entry.correct += 1;
      topics.set(topic, entry);
    }
    return (
      <div className="space-y-4 rounded-2xl border border-border/70 bg-background/60 p-4">
        <div className="flex items-center gap-4">
          <ProgressRing percent={result.percent} size={78} stroke={8} />
          <div>
            <p className="font-display text-base font-bold">Quiz complete</p>
            <p className="text-sm text-muted-foreground">
              You answered {result.correct} of {result.total} correctly.
              {typeof artifact.metadata.total_marks === "number"
                ? ` Score: ${result.percent}% of ${artifact.metadata.total_marks} marks.`
                : ""}
            </p>
            {isSample ? (
              <StudyBadge tone="warning" className="mt-1">
                Sample preview quiz
              </StudyBadge>
            ) : (
              <StudyBadge tone="success" className="mt-1">
                Graded and saved on the backend
              </StudyBadge>
            )}
          </div>
        </div>
        <div className="space-y-1.5">
          {[...topics.entries()].map(([topic, score]) => (
            <div
              key={topic}
              className="flex items-center justify-between rounded-xl bg-muted/40 px-3 py-2 text-sm"
            >
              <span>{topic}</span>
              <span className="font-semibold">
                {score.correct}/{score.total}
              </span>
            </div>
          ))}
        </div>
        <Button type="button" variant="outline" size="sm" onClick={restart} className="gap-2">
          <RotateCcw className="h-4 w-4" /> Try again
        </Button>
      </div>
    );
  }

  return (
    <div className="space-y-3 rounded-2xl border border-border/70 bg-background/60 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="grid h-8 w-8 place-items-center rounded-xl bg-accent text-accent-foreground">
            <CircleHelp className="h-4 w-4" />
          </span>
          <div>
            <p className="text-sm font-semibold">{artifact.title}</p>
            <p className="text-xs text-muted-foreground">
              Question {index + 1} of {total}
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          {isSample ? <StudyBadge tone="warning">Sample preview quiz</StudyBadge> : null}
          <StudyBadge tone="muted">
            {String(artifact.metadata.difficulty ?? current.difficulty ?? "medium")}
          </StudyBadge>
          {typeof artifact.metadata.total_marks === "number" ? (
            <StudyBadge tone="muted">{artifact.metadata.total_marks} marks</StudyBadge>
          ) : null}
          {typeof (current as { marks?: number }).marks === "number" ? (
            <StudyBadge tone="muted">
              {(current as { marks?: number }).marks}{" "}
              {(current as { marks?: number }).marks === 1 ? "mark" : "marks"}
            </StudyBadge>
          ) : null}
        </div>
      </div>

      <div className="h-1.5 overflow-hidden rounded-full bg-muted">
        <div
          className="h-full rounded-full bg-brand transition-all"
          style={{ width: `${((index + (checked ? 1 : 0)) / total) * 100}%` }}
        />
      </div>

      <p className="text-[15px] font-medium leading-7">{current.prompt}</p>

      {isObjective ? (
        <div className="grid gap-2" role="group" aria-label="Answer options">
          {current.options.map((option, optionIndex) => {
            const selected = draft === optionIndex;
            const correctOption = checked && optionIndex === current.answer_index;
            const wrongSelected = checked && selected && optionIndex !== current.answer_index;
            return (
              <button
                key={`${current.id}-${optionIndex}`}
                type="button"
                disabled={checked}
                onClick={() => setDraft(optionIndex)}
                className={cn(
                  "flex items-start gap-2.5 rounded-xl border px-3 py-2.5 text-start text-sm leading-6 transition",
                  correctOption
                    ? "border-success/50 bg-success-soft text-foreground"
                    : wrongSelected
                      ? "border-destructive/50 bg-destructive/10"
                      : selected
                        ? "border-primary bg-primary/5"
                        : "hover:border-primary/40 hover:bg-muted/40",
                )}
              >
                <span
                  className={cn(
                    "grid h-6 w-6 shrink-0 place-items-center rounded-lg text-xs font-bold",
                    correctOption
                      ? "bg-success text-white"
                      : wrongSelected
                        ? "bg-destructive text-white"
                        : selected
                          ? "bg-primary text-primary-foreground"
                          : "bg-muted text-muted-foreground",
                  )}
                >
                  {correctOption ? (
                    <Check className="h-3.5 w-3.5" />
                  ) : wrongSelected ? (
                    <X className="h-3.5 w-3.5" />
                  ) : (
                    optionLetter(optionIndex)
                  )}
                </span>
                <span>{option}</span>
              </button>
            );
          })}
        </div>
      ) : (
        <input
          value={typeof draft === "string" ? draft : ""}
          onChange={(event) => setDraft(event.target.value)}
          disabled={checked}
          placeholder={
            current.type === "fill_blank" ? "Type the missing word or phrase." : "Type your answer."
          }
          className="h-11 w-full rounded-xl border bg-background px-3 text-sm outline-none focus:border-primary focus:ring-4 focus:ring-primary/15 disabled:opacity-70"
        />
      )}

      {checked ? (
        <div
          role="status"
          className={cn(
            "space-y-1.5 rounded-xl border p-3 text-sm leading-6",
            isCorrect
              ? "border-success/30 bg-success-soft/60"
              : "border-destructive/30 bg-destructive/5",
          )}
        >
          <p className={cn("font-semibold", isCorrect ? "text-success" : "text-destructive")}>
            {isCorrect ? "Correct!" : "Not quite."}
            {!isCorrect && isObjective && typeof current.answer_index === "number"
              ? ` The correct answer is ${optionLetter(current.answer_index)} - ${current.options[current.answer_index] ?? ""}.`
              : null}
            {!isCorrect && !isObjective
              ? ` Expected answer: ${String(current.answer_index)}`
              : null}
          </p>
          {current.explanation ? <p className="text-foreground/80">{current.explanation}</p> : null}
        </div>
      ) : null}

      <div className="flex items-center justify-end gap-2">
        {!checked ? (
          <Button type="button" size="sm" disabled={!canSubmit} onClick={submit}>
            Check answer
          </Button>
        ) : (
          <Button type="button" size="sm" onClick={next}>
            {index + 1 >= total ? "See results" : "Next question"}
          </Button>
        )}
      </div>
    </div>
  );
}
