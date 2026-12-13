import {
  Bell,
  CalendarDays,
  HardDrive,
  Info,
  Send,
  BriefcaseBusiness,
  type LucideIcon,
} from "lucide-react";

import { usePrefs } from "@/lib/semster-store";
import { cn } from "@/lib/utils";

export type NoticeVariant =
  | "local-draft"
  | "sample-opportunities"
  | "no-announcement-feed"
  | "no-exam-feed"
  | "telegram-placeholder";

type Preset = {
  icon: LucideIcon;
  tag: { en: string; ar: string };
  title: { en: string; ar: string };
  body: { en: string; ar: string };
  tone: string;
};

const PRESETS: Record<NoticeVariant, Preset> = {
  "local-draft": {
    icon: HardDrive,
    tag: { en: "Prototype • browser-local", ar: "نموذج أولي • محفوظ في المتصفح" },
    title: {
      en: "Drafts are saved only in this browser",
      ar: "المسودات محفوظة في هذا المتصفح فقط",
    },
    body: {
      en: "CV, profile, skills and project drafts are stored locally on this device. They are not sent to the university or synced to other devices.",
      ar: "تُحفظ مسودات السيرة الذاتية والملف الشخصي والمهارات والمشاريع محليًا على هذا الجهاز، ولا تُرسل إلى الجامعة ولا تُزامن مع أجهزة أخرى.",
    },
    tone: "border-blue-500/25 bg-blue-500/8 text-blue-700 dark:text-blue-200",
  },
  "sample-opportunities": {
    icon: BriefcaseBusiness,
    tag: { en: "Prototype • sample data", ar: "نموذج أولي • بيانات توضيحية" },
    title: {
      en: "These opportunities are samples, not live listings",
      ar: "هذه الفرص أمثلة توضيحية وليست إعلانات حقيقية",
    },
    body: {
      en: "No job board or employer feed is connected. The listings illustrate the layout and saving workflow only.",
      ar: "لا يوجد اتصال بأي منصة توظيف أو جهة عمل. القوائم تعرض الشكل وآلية الحفظ فقط.",
    },
    tone: "border-amber-500/25 bg-amber-500/8 text-amber-700 dark:text-amber-200",
  },
  "no-announcement-feed": {
    icon: Bell,
    tag: { en: "Prototype • no live feed", ar: "نموذج أولي • بدون تغذية مباشرة" },
    title: { en: "Announcements are examples", ar: "الإعلانات هنا أمثلة" },
    body: {
      en: "No official university announcement feed is connected. Always check the faculty's official channels for real notices.",
      ar: "لا يوجد اتصال بتغذية إعلانات رسمية من الجامعة. راجع القنوات الرسمية للكلية للحصول على الإعلانات الفعلية.",
    },
    tone: "border-orange-500/25 bg-orange-500/8 text-orange-700 dark:text-orange-200",
  },
  "no-exam-feed": {
    icon: CalendarDays,
    tag: { en: "Prototype • not synced", ar: "نموذج أولي • غير متزامن" },
    title: {
      en: "Exam dates are not officially synced",
      ar: "مواعيد الامتحانات غير متزامنة رسميًا",
    },
    body: {
      en: "Dates and deadlines shown here are placeholders or your own reminders. The official exam schedule is not connected.",
      ar: "التواريخ والمواعيد المعروضة هنا توضيحية أو تذكيرات أضفتها بنفسك. جدول الامتحانات الرسمي غير متصل.",
    },
    tone: "border-red-500/25 bg-red-500/8 text-red-700 dark:text-red-200",
  },
  "telegram-placeholder": {
    icon: Send,
    tag: { en: "Prototype • integration placeholder", ar: "نموذج أولي • تكامل غير مفعّل" },
    title: { en: "Telegram is not connected", ar: "تيليجرام غير متصل" },
    body: {
      en: "There is no Telegram sign-in, bot, messaging or API connection in this prototype. Preferences you set here are stored in the browser only.",
      ar: "لا يوجد تسجيل دخول أو بوت أو إرسال رسائل أو اتصال بواجهة تيليجرام في هذا النموذج. الإعدادات التي تضبطها هنا تُحفظ في المتصفح فقط.",
    },
    tone: "border-sky-500/25 bg-sky-500/8 text-sky-700 dark:text-sky-200",
  },
};

type PrototypeNoticeProps = {
  variant: NoticeVariant;
  className?: string;
  compact?: boolean;
};

export function PrototypeNotice({ variant, className, compact = false }: PrototypeNoticeProps) {
  const { lang } = usePrefs();
  const ar = lang === "ar";
  const preset = PRESETS[variant];
  const Icon = preset.icon;

  return (
    <div
      role="note"
      className={cn("flex items-start gap-3 rounded-2xl border p-3.5", preset.tone, className)}
    >
      <div className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-background/70">
        <Icon className="h-4 w-4" />
      </div>
      <div className="min-w-0">
        <span className="inline-flex items-center gap-1 text-[0.65rem] font-bold uppercase tracking-[0.14em] opacity-80">
          <Info className="h-3 w-3" />
          {ar ? preset.tag.ar : preset.tag.en}
        </span>
        <p className="mt-0.5 text-sm font-bold">{ar ? preset.title.ar : preset.title.en}</p>
        {!compact && (
          <p className="mt-1 text-xs leading-5 text-muted-foreground">
            {ar ? preset.body.ar : preset.body.en}
          </p>
        )}
      </div>
    </div>
  );
}
