import { ArrowRight, Target } from "lucide-react";
import { useStudyWorkspace } from "@/lib/study-agent/store";
import type { StudyAgentChoice, StudyView } from "@/lib/study-agent/types";
import { ProgressRing, StudyBadge } from "../shared";
import { ProgressTopicList, displayMaterialName } from "../StudyProgressPanel";

export function StudyProgressView({
  onNavigate,
  onAsk,
}: {
  onNavigate: (view: StudyView) => void;
  onAsk: (message: string, agent?: StudyAgentChoice) => void;
}) {
  const { progress, mode } = useStudyWorkspace();
  const topics = progress?.topics ?? [];
  const percent = Math.max(0, Math.min(100, Math.round(progress?.percent ?? 0)));
  const currentTopic =
    topics.find((topic) => topic.status === "current") ??
    topics.find((topic) => topic.status === "upcoming");
  const readyCount = topics.filter((topic) => topic.status === "completed").length;

  return (
    <div className="space-y-5">
      {progress && topics.length ? (
        <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_320px]">
          <section className="rounded-3xl border border-border/70 bg-card p-5 shadow-soft sm:p-6">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="min-w-0">
                <p className="text-xs font-semibold uppercase tracking-wider text-primary">
                  Current material
                </p>
                <h2 className="mt-1 font-display text-xl font-bold">
                  {displayMaterialName(progress.file_name)}
                </h2>
                <p className="mt-1 text-sm text-muted-foreground">
                  {progress.completed} of {progress.total} topics completed
                </p>
              </div>
              {mode === "preview" ? <StudyBadge tone="warning">Sample preview</StudyBadge> : null}
            </div>

            <div className="mt-5 flex flex-wrap items-center gap-6">
              <ProgressRing percent={percent} size={116} stroke={11} />
              <div className="min-w-[200px] flex-1">
                <p className="text-sm font-semibold">Topic coverage</p>
                <p className="mt-0.5 text-xs leading-5 text-muted-foreground">
                  {readyCount} completed · {topics.filter((t) => t.status === "current").length} in
                  progress · {topics.filter((t) => t.status === "upcoming").length} upcoming
                </p>
                <div
                  className="mt-3 h-2.5 overflow-hidden rounded-full bg-muted"
                  aria-hidden="true"
                >
                  <div
                    className="h-full rounded-full bg-gradient-to-r from-primary to-[#7c5cff] transition-all duration-500"
                    style={{ width: `${percent}%` }}
                  />
                </div>
              </div>
            </div>

            <div className="mt-6">
              <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                Topics
              </h3>
              <ProgressTopicList topics={topics} />
            </div>
          </section>

          <div className="space-y-4">
            <section className="rounded-3xl border border-border/70 bg-card p-5 shadow-soft">
              <h3 className="font-display text-base font-bold">Next step</h3>
              {currentTopic ? (
                <>
                  <p className="mt-1 text-sm leading-6 text-muted-foreground">
                    {currentTopic.status === "current"
                      ? `You are currently on “${currentTopic.label}”.`
                      : `The next upcoming topic is “${currentTopic.label}”.`}
                  </p>
                  <button
                    type="button"
                    onClick={() =>
                      onAsk(
                        `Explain "${currentTopic.label}" from ${progress.file_name ?? "my selected file"} in simple steps with an example.`,
                        "tutor",
                      )
                    }
                    className="mt-4 inline-flex h-10 items-center gap-2 rounded-xl bg-gradient-to-br from-primary to-[#6d4df5] px-4 text-sm font-semibold text-white shadow-glow transition hover:brightness-110"
                  >
                    Ask the tutor to explain <ArrowRight className="h-4 w-4" />
                  </button>
                </>
              ) : (
                <p className="mt-1 text-sm leading-6 text-muted-foreground">
                  All topics in this material are marked completed. Review any topic by asking the
                  tutor a question.
                </p>
              )}
              <button
                type="button"
                onClick={() => onNavigate("agent")}
                className="mt-3 block text-xs font-semibold text-primary underline-offset-2 hover:underline"
              >
                Open Study Agent
              </button>
            </section>

            <section className="rounded-3xl border border-border/70 bg-card p-5 text-xs leading-6 text-muted-foreground shadow-soft">
              <h3 className="font-display text-sm font-bold text-foreground">How progress works</h3>
              <p className="mt-1.5">
                Progress reflects topic coverage recorded by the Study Agent for the selected study
                file. It is a study aid, not a grade, and is stored with your account when the live
                backend is connected.
              </p>
            </section>
          </div>
        </div>
      ) : (
        <div className="rounded-3xl border border-dashed bg-card/60 px-6 py-16 text-center">
          <span className="mx-auto grid h-12 w-12 place-items-center rounded-2xl bg-primary/10 text-primary">
            <Target className="h-5 w-5" />
          </span>
          <h2 className="mt-3 font-display text-lg font-bold">No progress topics yet</h2>
          <p className="mx-auto mt-1 max-w-md text-sm leading-6 text-muted-foreground">
            Progress appears once the Study Agent has worked with a ready study file. Ask for an
            explanation or a summary to get started.
          </p>
          <button
            type="button"
            onClick={() => onNavigate("agent")}
            className="mt-4 inline-flex h-10 items-center gap-2 rounded-xl bg-primary px-4 text-sm font-semibold text-primary-foreground transition hover:bg-primary/90"
          >
            Open Study Agent <ArrowRight className="h-4 w-4" />
          </button>
        </div>
      )}
    </div>
  );
}
