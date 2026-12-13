import { useState } from "react";
import {
  BookOpen,
  ChevronDown,
  ClipboardCheck,
  FileText,
  GraduationCap,
  ListChecks,
  LockKeyhole,
  StickyNote,
  type LucideIcon,
} from "lucide-react";
import { toast } from "sonner";

import type { AnswerSource, SourceKind } from "@/lib/answer-meta";
import { usePrefs } from "@/lib/semster-store";
import { cn } from "@/lib/utils";

const KINDS: Record<SourceKind, { icon: LucideIcon; en: string; ar: string; classes: string }> = {
  course: {
    icon: BookOpen,
    en: "Course catalogue",
    ar: "كتالوج المقررات",
    classes: "bg-blue-500/12 text-blue-600 dark:text-blue-300",
  },
  study_plan: {
    icon: GraduationCap,
    en: "Study plan",
    ar: "الخطة الدراسية",
    classes: "bg-emerald-500/12 text-emerald-600 dark:text-emerald-300",
  },
  requirement: {
    icon: ListChecks,
    en: "Requirement rule",
    ar: "قاعدة متطلبات",
    classes: "bg-cyan-500/12 text-cyan-600 dark:text-cyan-300",
  },
  programme_note: {
    icon: StickyNote,
    en: "Programme note",
    ar: "ملاحظة البرنامج",
    classes: "bg-amber-500/12 text-amber-600 dark:text-amber-300",
  },
  student_record: {
    icon: LockKeyhole,
    en: "Your student record",
    ar: "سجلك الأكاديمي",
    classes: "bg-violet-500/12 text-violet-600 dark:text-violet-300",
  },
};

function contextLine(source: AnswerSource, ar: boolean): string {
  const parts: string[] = [];
  if (source.programme) parts.push(source.programme);
  if (source.code) parts.push(source.code);
  if (source.level !== undefined)
    parts.push(ar ? `المستوى ${source.level}` : `Level ${source.level}`);
  if (source.semester !== undefined)
    parts.push(ar ? `الفصل ${source.semester}` : `Semester ${source.semester}`);
  return parts.join(" • ");
}

type SourceCardProps = {
  source: AnswerSource;
  index: number;
  className?: string;
  onOpen?: () => void;
};

export function SourceCard({ source, index, className, onOpen }: SourceCardProps) {
  const { lang } = usePrefs();
  const ar = lang === "ar";
  const kind = KINDS[source.kind] ?? KINDS.course;
  const Icon = kind.icon;
  const context = contextLine(source, ar);

  const copyReference = async () => {
    const ref = source.reference ?? `${source.title}${source.code ? ` (${source.code})` : ""}`;
    try {
      await navigator.clipboard.writeText(ref);
      toast.success(ar ? "تم نسخ المرجع." : "Reference copied.");
    } catch {
      toast.error(ar ? "تعذر نسخ المرجع." : "Could not copy the reference.");
    }
  };

  return (
    <article
      className={cn(
        "group overflow-hidden rounded-2xl border bg-background shadow-soft transition hover:border-primary/30 hover:shadow-glow",
        "animate-in fade-in slide-in-from-bottom-1 duration-300",
        className,
      )}
      style={{ animationDelay: `${index * 60}ms` }}
    >
      <div className="flex items-start gap-3 border-b bg-muted/30 px-3.5 py-3">
        <div className={cn("grid h-9 w-9 shrink-0 place-items-center rounded-xl", kind.classes)}>
          <Icon className="h-4 w-4" />
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex items-center justify-between gap-2">
            <p className="truncate text-sm font-bold">{source.title}</p>
            <span className="shrink-0 rounded-full border bg-background px-2 py-0.5 text-[0.62rem] font-bold text-muted-foreground">
              [{index + 1}]
            </span>
          </div>
          <p className="mt-0.5 text-xs text-muted-foreground">
            {ar ? kind.ar : kind.en}
            {context ? ` • ${context}` : ""}
          </p>
        </div>
      </div>

      {source.snippet && (
        <p className="px-3.5 py-3 text-sm leading-6 text-muted-foreground line-clamp-3">
          {source.snippet}
        </p>
      )}

      <div className="flex items-center justify-between gap-2 border-t px-3.5 py-2">
        <span className="truncate text-[0.68rem] text-muted-foreground">
          {source.reference ??
            (ar ? "مرجع من قاعدة البيانات الأكاديمية" : "Academic database reference")}
        </span>
        <div className="flex shrink-0 items-center gap-1">
          {onOpen && (
            <button
              type="button"
              onClick={onOpen}
              className="inline-flex h-7 items-center rounded-lg px-2 text-[0.68rem] font-semibold text-muted-foreground transition hover:bg-accent focus:outline-none focus:ring-2 focus:ring-ring"
            >
              {ar ? "التفاصيل" : "Details"}
            </button>
          )}
          <button
            type="button"
            onClick={copyReference}
            className="inline-flex h-7 items-center gap-1 rounded-lg px-2 text-[0.68rem] font-semibold text-primary transition hover:bg-primary/10 focus:outline-none focus:ring-2 focus:ring-ring"
          >
            <ClipboardCheck className="h-3.5 w-3.5" />
            {ar ? "نسخ" : "Copy"}
          </button>
        </div>
      </div>
    </article>
  );
}

type SourceListProps = {
  sources: AnswerSource[];
  warnings?: string[];
  defaultOpen?: boolean;
  className?: string;
  onOpen?: (source: AnswerSource) => void;
};

export function SourceList({
  sources,
  warnings = [],
  defaultOpen = false,
  className,
  onOpen,
}: SourceListProps) {
  const { lang } = usePrefs();
  const ar = lang === "ar";
  const [open, setOpen] = useState(defaultOpen);

  if (sources.length === 0 && warnings.length === 0) return null;

  return (
    <div className={cn("rounded-2xl border bg-card/60", className)}>
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
        className="flex w-full items-center justify-between gap-3 px-3.5 py-2.5 text-start focus:outline-none focus-visible:ring-2 focus-visible:ring-ring rounded-2xl"
      >
        <span className="inline-flex items-center gap-2 text-sm font-semibold">
          <FileText className="h-4 w-4 text-primary" />
          {ar ? "ما السجلات التي استُخدمت؟" : "What records were used?"}
          <span className="rounded-full bg-primary/10 px-2 py-0.5 text-[0.65rem] font-bold text-primary">
            {sources.length}
          </span>
        </span>
        <ChevronDown
          className={cn("h-4 w-4 text-muted-foreground transition", open && "rotate-180")}
        />
      </button>

      {open && (
        <div className="space-y-3 border-t px-3.5 py-3">
          {warnings.length > 0 && (
            <ul className="space-y-1 rounded-xl border border-warning/25 bg-warning/10 px-3 py-2 text-xs text-muted-foreground">
              {warnings.map((w) => (
                <li key={w}>• {w}</li>
              ))}
            </ul>
          )}

          {sources.length > 0 ? (
            <div className="grid gap-3 sm:grid-cols-2">
              {sources.map((source, index) => (
                <SourceCard
                  key={source.id ?? `${source.kind}-${index}`}
                  source={source}
                  index={index}
                  {...(onOpen ? { onOpen: () => onOpen(source) } : {})}
                />
              ))}
            </div>
          ) : (
            <p className="text-xs text-muted-foreground">
              {ar
                ? "لم تُستخدم سجلات لهذه الإجابة. إذا كانت المعلومة غير متاحة فسيقول سمستر ذلك صراحة."
                : "No records were used for this answer. If the information is unavailable, SEMSTER says so explicitly."}
            </p>
          )}
        </div>
      )}
    </div>
  );
}
