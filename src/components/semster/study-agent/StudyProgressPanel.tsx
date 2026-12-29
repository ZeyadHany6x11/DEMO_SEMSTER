import { CheckCircle2, Circle, Play, Target } from "lucide-react";
import { useStudyWorkspace } from "@/lib/study-agent/store";
import type { StudyProgress, StudyProgressTopic } from "@/lib/study-agent/types";
import { cn } from "@/lib/utils";
import { ProgressRing, StudyBadge } from "./shared";

export function displayMaterialName(fileName?: string | null): string {
  if (!fileName) return "No material selected";
  return fileName.replace(/\.[a-z0-9]{2,6}$/i, "");
}

export function ProgressTopicList({
  topics,
  className,
}: {
  topics: StudyProgressTopic[];
  className?: string;
}) {
  return (
    <ul className={cn("space-y-1", className)}>
      {topics.map((topic) => {
        const completed = topic.status === "completed";
        const current = topic.status === "current";
        return (
          <li
            key={topic.id}
            className={cn(
              "flex items-center gap-2.5 rounded-xl px-2.5 py-2 text-[13px] leading-5 transition",
              current ? "bg-accent/60 font-semibold text-accent-foreground" : "text-foreground/75",
              completed && "text-foreground/80",
            )}
          >
            {completed ? (
              <CheckCircle2
                className="h-[18px] w-[18px] shrink-0 fill-success text-white"
                aria-label="Completed"
              />
            ) : current ? (
              <span className="grid h-[18px] w-[18px] shrink-0 place-items-center rounded-full bg-primary text-white">
                <Play
                  className="h-2.5 w-2.5 translate-x-px fill-current"
                  aria-label="Current topic"
                />
              </span>
            ) : (
              <Circle
                className="h-[18px] w-[18px] shrink-0 text-muted-foreground/45"
                aria-label="Upcoming"
              />
            )}
            <span className="min-w-0 flex-1">
              {topic.label}
              {current ? " (Current)" : ""}
            </span>
          </li>
        );
      })}
    </ul>
  );
}

function ProgressBody({ progress }: { progress: StudyProgress }) {
  const percent = Math.max(0, Math.min(100, Math.round(progress.percent || 0)));
  const hasTopics = progress.topics.length > 0;
  if (!hasTopics) {
    return (
      <p className="mt-3 rounded-2xl border border-dashed bg-muted/30 px-4 py-5 text-xs leading-5 text-muted-foreground">
        No progress topics yet. Ask the Study Assistant to explain a topic or prepare a summary to
        start tracking what you have covered.
      </p>
    );
  }
  return (
    <>
      <div className="mt-4 flex items-center gap-4">
        <ProgressRing percent={percent} size={88} stroke={9} />
        <div className="min-w-0 flex-1">
          <p className="truncate font-display text-sm font-bold leading-5">
            {displayMaterialName(progress.file_name)}
          </p>
          <p className="mt-0.5 text-xs text-muted-foreground">
            {progress.completed} of {progress.total} topics completed
          </p>
          <div className="mt-2 h-2 overflow-hidden rounded-full bg-muted" aria-hidden="true">
            <div
              className="h-full rounded-full bg-brand transition-all duration-500"
              style={{ width: `${percent}%` }}
            />
          </div>
        </div>
      </div>
      <ProgressTopicList topics={progress.topics} className="mt-4" />
      {progress.completed === progress.total && progress.total > 0 ? (
        <p className="mt-3 text-xs font-medium text-success">
          All topics completed for this material.
        </p>
      ) : null}
    </>
  );
}

export function StudyProgressPanel({ className }: { className?: string }) {
  const { progress, mode } = useStudyWorkspace();

  return (
    <section
      aria-label="Learning progress"
      className={cn("rounded-2xl border border-border/70 bg-card p-4 shadow-soft", className)}
    >
      <div className="flex items-start gap-3">
        <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-accent text-accent-foreground">
          <Target className="h-5 w-5" />
        </span>
        <div className="min-w-0 flex-1">
          <h2 className="font-display text-[17px] font-bold leading-tight">Learning progress</h2>
          <p className="mt-0.5 text-xs leading-5 text-muted-foreground">
            Your progress on this material.
          </p>
        </div>
        {mode === "preview" ? (
          <StudyBadge tone="warning" className="shrink-0">
            Sample
          </StudyBadge>
        ) : null}
      </div>

      {progress ? (
        <ProgressBody progress={progress} />
      ) : (
        <p className="mt-4 rounded-2xl border border-dashed bg-muted/30 px-4 py-5 text-xs leading-5 text-muted-foreground">
          Select a ready study file to see topic progress. Progress appears after the Study Assistant
          has worked with your materials.
        </p>
      )}
    </section>
  );
}
