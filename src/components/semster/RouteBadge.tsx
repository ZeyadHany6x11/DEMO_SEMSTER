import {
  BrainCircuit,
  CircleSlash,
  Layers3,
  LockKeyhole,
  MessageCircle,
  Sparkles,
  SearchCheck,
  Timer,
  type LucideIcon,
} from "lucide-react";

import type { AnswerBasis, AnswerRoute } from "@/lib/answer-meta";
import { usePrefs } from "@/lib/semster-store";
import { cn } from "@/lib/utils";

type RouteStyle = {
  icon: LucideIcon;
  en: string;
  ar: string;
  classes: string;
};

const ROUTES: Record<AnswerRoute, RouteStyle> = {
  structured: {
    icon: SearchCheck,
    en: "Answered using Structured Lookup",
    ar: "تمت الإجابة عبر البحث المنظم",
    classes: "border-blue-500/25 bg-blue-500/10 text-blue-700 dark:text-blue-200",
  },
  hybrid: {
    icon: Layers3,
    en: "Answered using Hybrid Retrieval",
    ar: "تمت الإجابة عبر الاسترجاع الهجين",
    classes: "border-cyan-500/25 bg-cyan-500/10 text-cyan-700 dark:text-cyan-200",
  },
  student_record: {
    icon: LockKeyhole,
    en: "Answered using Student Record + Lookup",
    ar: "تمت الإجابة عبر سجل الطالب + البحث المنظم",
    classes: "border-violet-500/25 bg-violet-500/10 text-violet-700 dark:text-violet-200",
  },
  identity: {
    icon: Sparkles,
    en: "Answered from SEMSTER profile",
    ar: "تمت الإجابة من ملف تعريف سمستر",
    classes: "border-sky-500/25 bg-sky-500/10 text-sky-700 dark:text-sky-200",
  },
  conversation: {
    icon: MessageCircle,
    en: "Conversational reply",
    ar: "رد محادثة",
    classes: "border-teal-500/25 bg-teal-500/10 text-teal-700 dark:text-teal-200",
  },
  agentic: {
    icon: BrainCircuit,
    en: "Answered using Agentic RAG",
    ar: "تمت الإجابة عبر الاسترجاع الوكيل متعدد الخطوات",
    classes: "border-amber-500/25 bg-amber-500/10 text-amber-700 dark:text-amber-200",
  },
  none: {
    icon: CircleSlash,
    en: "No records were used",
    ar: "لم تُستخدم أي سجلات",
    classes: "border-border bg-muted/40 text-muted-foreground",
  },
  unknown: {
    icon: CircleSlash,
    en: "Route details were not recorded",
    ar: "لم تُسجل تفاصيل مسار هذه الإجابة",
    classes: "border-border bg-muted/40 text-muted-foreground",
  },
};

const BASIS: Record<AnswerBasis, { en: string; ar: string }> = {
  documents: { en: "University records", ar: "السجلات الجامعية" },
  record: { en: "Your record", ar: "سجلك الأكاديمي" },
  both: { en: "Catalogue + your record", ar: "الكتالوج + سجلك" },
  none: { en: "No data basis", ar: "بدون أساس بيانات" },
};

type RouteBadgeProps = {
  route: AnswerRoute;
  basis?: AnswerBasis;
  latencyMs?: number;
  className?: string;
  language?: "en" | "ar";
};

export function RouteBadge({ route, basis, latencyMs, className, language }: RouteBadgeProps) {
  const { lang } = usePrefs();
  const ar = language ? language === "ar" : lang === "ar";
  const style = ROUTES[route] ?? ROUTES.none;
  const Icon = style.icon;

  return (
    <div className={cn("flex flex-wrap items-center gap-2", className)}>
      <span
        className={cn(
          "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[0.7rem] font-bold",
          style.classes,
        )}
      >
        <Icon className="h-3.5 w-3.5" />
        {ar ? style.ar : style.en}
      </span>

      {basis && basis !== "none" && (
        <>
          <span aria-hidden="true" className="text-muted-foreground/60">·</span>
          <span className="inline-flex items-center rounded-full border bg-background px-2.5 py-1 text-[0.68rem] font-semibold text-muted-foreground">
            {ar ? BASIS[basis].ar : BASIS[basis].en}
          </span>
        </>
      )}

      {typeof latencyMs === "number" && latencyMs > 0 && (
        <>
          <span aria-hidden="true" className="text-muted-foreground/60">·</span>
          <span className="inline-flex items-center gap-1 text-[0.68rem] text-muted-foreground">
            <Timer className="h-3 w-3" />
            {latencyMs < 1000 ? `${Math.round(latencyMs)} ms` : `${(latencyMs / 1000).toFixed(1)} s`}
          </span>
        </>
      )}
    </div>
  );
}
