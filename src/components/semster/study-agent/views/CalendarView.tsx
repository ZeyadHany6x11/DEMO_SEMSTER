import { CalendarDays, Clock, Sparkles } from "lucide-react";
import { useStudyWorkspace } from "@/lib/study-agent/store";
import type { StudyAgentChoice, StudyView } from "@/lib/study-agent/types";
import { StudyBadge } from "../shared";

const WEEKDAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];

function startOfDay(date: Date): Date {
  return new Date(date.getFullYear(), date.getMonth(), date.getDate());
}

function addDays(date: Date, days: number): Date {
  const next = new Date(date);
  next.setDate(next.getDate() + days);
  return next;
}

export function StudyCalendarView({
  onNavigate,
  onAsk,
}: {
  onNavigate: (view: StudyView) => void;
  onAsk: (message: string, agent?: StudyAgentChoice) => void;
}) {
  const { progress, mode } = useStudyWorkspace();
  const topics = progress?.topics ?? [];
  const today = startOfDay(new Date());

  const blocks = Array.from({ length: 7 }, (_, index) => {
    const date = addDays(today, index);
    const topic = topics[index];
    const isRest = index === 6;
    if (topic) {
      const action =
        topic.status === "completed"
          ? "Quick review of the key ideas"
          : topic.status === "current"
            ? "Focus block: learn this topic with the tutor"
            : "Preview the topic and note questions";
      return {
        key: `day-${index}`,
        date,
        isToday: index === 0,
        title: topic.label,
        status: topic.status,
        action,
        minutes: topic.status === "current" ? 45 : 30,
        topicLabel: topic.label,
      };
    }
    return {
      key: `day-${index}`,
      date,
      isToday: index === 0,
      title: isRest ? "Rest & recap" : "Practice & consolidate",
      status: null,
      action: isRest
        ? "Light review or rest — no new material scheduled."
        : "Revisit weak points, or ask the Study Assistant for a short quiz on your notes.",
      minutes: isRest ? 0 : 25,
      topicLabel: null,
    };
  });

  return (
    <div className="space-y-5">
      <p className="rounded-2xl border border-warning/30 bg-warning/10 px-4 py-3 text-xs leading-5 text-foreground/80">
        <strong>Suggested revision blocks only.</strong> This plan is generated in your browser from
        the topic progress recorded for your selected material. SEMSTER does not sync with Google,
        Outlook or other calendars yet, and nothing has been added to an external calendar.
      </p>

      {topics.length ? (
        <div className="grid gap-3.5 md:grid-cols-2 xl:grid-cols-3">
          {blocks.map((block) => (
            <section
              key={block.key}
              className={
                block.isToday
                  ? "rounded-2xl border border-primary/35 bg-accent/40 p-4 shadow-soft"
                  : "rounded-2xl border border-border/70 bg-card p-4 shadow-soft"
              }
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <p className="text-xs font-semibold uppercase tracking-wider text-primary">
                    {block.isToday ? "Today" : WEEKDAYS[block.date.getDay()]}
                  </p>
                  <p className="mt-0.5 font-display text-base font-bold">
                    {block.date.toLocaleDateString(undefined, { month: "short", day: "numeric" })}
                  </p>
                </div>
                {block.status ? (
                  <StudyBadge
                    tone={
                      block.status === "completed"
                        ? "success"
                        : block.status === "current"
                          ? "primary"
                          : "muted"
                    }
                  >
                    {block.status === "completed"
                      ? "Review"
                      : block.status === "current"
                        ? "Current"
                        : "Upcoming"}
                  </StudyBadge>
                ) : (
                  <StudyBadge tone="muted">Open</StudyBadge>
                )}
              </div>

              <p className="mt-3 text-sm font-semibold leading-6">{block.title}</p>
              <p className="mt-1 text-xs leading-5 text-muted-foreground">{block.action}</p>

              <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
                <span className="inline-flex items-center gap-1.5 text-[11px] text-muted-foreground">
                  <Clock className="h-3.5 w-3.5" />
                  {block.minutes > 0 ? `${block.minutes} min suggested` : "No fixed block"}
                </span>
                {block.topicLabel ? (
                  <button
                    type="button"
                    onClick={() =>
                      onAsk(
                        `Help me revise "${block.topicLabel}"${
                          progress?.file_name ? ` from ${progress.file_name}` : ""
                        } in simple steps.`,
                        "tutor",
                      )
                    }
                    className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-primary/30 px-2.5 text-[11px] font-semibold text-primary transition hover:bg-primary/5"
                  >
                    <Sparkles className="h-3 w-3" /> Study this
                  </button>
                ) : null}
              </div>
            </section>
          ))}
        </div>
      ) : (
        <div className="rounded-2xl border border-dashed bg-card/60 px-6 py-16 text-center">
          <span className="mx-auto grid h-12 w-12 place-items-center rounded-2xl bg-accent text-accent-foreground">
            <CalendarDays className="h-5 w-5" />
          </span>
          <h2 className="mt-3 font-display text-lg font-bold">No revision blocks yet</h2>
          <p className="mx-auto mt-1 max-w-md text-sm leading-6 text-muted-foreground">
            Once the Study Assistant has recorded progress topics for a material, suggested 7-day
            revision blocks will appear here.
          </p>
          <button
            type="button"
            onClick={() => onNavigate("agent")}
            className="mt-4 inline-flex h-10 items-center gap-2 rounded-xl bg-brand px-4 text-sm font-semibold text-navy shadow-soft transition hover:brightness-110"
          >
            Open Study Chat
          </button>
        </div>
      )}

      {mode === "preview" ? (
        <p className="text-xs text-muted-foreground">
          Sample preview: topics come from the labelled sample progress for Neural Networks.pdf.
        </p>
      ) : null}
    </div>
  );
}
