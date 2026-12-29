import { useState } from "react";
import {
  CalendarClock,
  Check,
  Flame,
  GraduationCap,
  Leaf,
  Loader2,
  Zap,
  type LucideIcon,
} from "lucide-react";
import { sendMessage } from "@/lib/study-agent/store";
import type { StudyAgentChoice, StudyArtifact } from "@/lib/study-agent/types";
import { cn } from "@/lib/utils";

type ChoiceOption = {
  id: string;
  label_en: string;
  label_ar: string;
  description_en: string;
  description_ar: string;
  message: string;
};

const OPTION_STYLE: Record<
  string,
  { icon: LucideIcon; gradient: string; ring: string; chip: string }
> = {
  easy: {
    icon: Leaf,
    gradient: "from-emerald-400/25 via-emerald-400/10 to-transparent",
    ring: "hover:border-emerald-400/70 focus-visible:ring-emerald-400/50",
    chip: "bg-emerald-400/20 text-emerald-600 dark:text-emerald-300",
  },
  medium: {
    icon: Zap,
    gradient: "from-amber-400/25 via-amber-400/10 to-transparent",
    ring: "hover:border-amber-400/70 focus-visible:ring-amber-400/50",
    chip: "bg-amber-400/20 text-amber-600 dark:text-amber-300",
  },
  hard: {
    icon: Flame,
    gradient: "from-rose-500/25 via-rose-500/10 to-transparent",
    ring: "hover:border-rose-500/70 focus-visible:ring-rose-500/50",
    chip: "bg-rose-500/20 text-rose-600 dark:text-rose-300",
  },
  midterm: {
    icon: CalendarClock,
    gradient: "from-sky-400/25 via-sky-400/10 to-transparent",
    ring: "hover:border-sky-400/70 focus-visible:ring-sky-400/50",
    chip: "bg-sky-400/20 text-sky-600 dark:text-sky-300",
  },
  final: {
    icon: GraduationCap,
    gradient: "from-violet-500/25 via-violet-500/10 to-transparent",
    ring: "hover:border-violet-500/70 focus-visible:ring-violet-500/50",
    chip: "bg-violet-500/20 text-violet-600 dark:text-violet-300",
  },
};

/**
 * Beautiful option buttons for quiz/exam setup (difficulty, midterm/final).
 * The backend sends a `choice_prompt` artifact; clicking an option sends its
 * encoded follow-up message, which the backend parses deterministically.
 */
export function StudyChoicePrompt({ artifact }: { artifact: StudyArtifact }) {
  const metadata = artifact.metadata as Record<string, unknown>;
  const options = (Array.isArray(metadata.options) ? metadata.options : []) as ChoiceOption[];
  const arabic = metadata.language === "ar";
  const agent = (typeof metadata.agent === "string" ? metadata.agent : "auto") as StudyAgentChoice;
  const [picked, setPicked] = useState<string | null>(null);

  if (!options.length) return null;

  const choose = (option: ChoiceOption) => {
    if (picked) return;
    setPicked(option.id);
    void sendMessage(option.message, { agent });
  };

  return (
    <div
      dir={arabic ? "rtl" : "ltr"}
      className={cn(
        "grid gap-2.5",
        options.length === 3 ? "sm:grid-cols-3" : "sm:grid-cols-2",
      )}
      role="group"
      aria-label={artifact.title}
    >
      {options.map((option) => {
        const style = OPTION_STYLE[option.id] ?? OPTION_STYLE.medium;
        const Icon = style.icon;
        const selected = picked === option.id;
        return (
          <button
            key={option.id}
            type="button"
            disabled={picked !== null}
            onClick={() => choose(option)}
            className={cn(
              "group relative overflow-hidden rounded-2xl border border-border/70 bg-card p-4 text-start shadow-sm transition-all duration-200",
              "hover:-translate-y-0.5 hover:shadow-md focus-visible:outline-none focus-visible:ring-2",
              style.ring,
              selected && "border-primary ring-2 ring-primary/40",
              picked !== null && !selected && "opacity-45",
            )}
          >
            <span
              aria-hidden="true"
              className={cn(
                "pointer-events-none absolute inset-0 bg-gradient-to-br opacity-90 transition-opacity group-hover:opacity-100",
                style.gradient,
              )}
            />
            <span className="relative flex flex-col gap-2">
              <span className="flex items-center justify-between">
                <span className={cn("grid h-10 w-10 place-items-center rounded-xl", style.chip)}>
                  <Icon className="h-5 w-5" />
                </span>
                {selected ? (
                  <Loader2 className="h-4 w-4 animate-spin text-primary" />
                ) : (
                  <Check className="h-4 w-4 text-muted-foreground opacity-0 transition-opacity group-hover:opacity-60" />
                )}
              </span>
              <span className="font-display text-base font-bold leading-tight">
                {arabic ? option.label_ar : option.label_en}
                <span className="ms-2 text-xs font-semibold text-muted-foreground">
                  {arabic ? option.label_en : option.label_ar}
                </span>
              </span>
              <span className="text-xs leading-5 text-muted-foreground">
                {arabic ? option.description_ar : option.description_en}
              </span>
            </span>
          </button>
        );
      })}
    </div>
  );
}
