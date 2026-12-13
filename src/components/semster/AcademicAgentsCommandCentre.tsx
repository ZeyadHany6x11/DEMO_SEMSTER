import { useMemo, useState } from "react";
import {
  ArrowRight,
  BookOpenCheck,
  BrainCircuit,
  CheckCircle2,
  Clipboard,
  Database,
  GraduationCap,
  Layers3,
  LineChart,
  LockKeyhole,
  MessageSquareText,
  Network,
  Route,
  SearchCheck,
  ShieldCheck,
  Sparkles,
  Zap,
  type LucideIcon,
} from "lucide-react";
import { Link } from "@tanstack/react-router";
import { toast } from "sonner";

import { LogoMark } from "@/components/semster/Logo";
import { usePrefs } from "@/lib/semster-store";
import { cn } from "@/lib/utils";

type LocalText = {
  en: string;
  ar: string;
};

type AgentId = "course" | "hybrid" | "plan" | "progress" | "planning";

type Agent = {
  id: AgentId;
  icon: LucideIcon;
  title: LocalText;
  subtitle: LocalText;
  bestFor: LocalText[];
  dataUsed: LocalText[];
  example: LocalText;
  route: LocalText;
  confidence: LocalText;
  classes: {
    card: string;
    icon: string;
    badge: string;
    glow: string;
    border: string;
  };
};

const agents: Agent[] = [
  {
    id: "course",
    icon: BookOpenCheck,
    title: { en: "Course Facts Agent", ar: "وكيل حقائق المقررات" },
    subtitle: {
      en: "Fast answers for course codes, credit hours, prerequisites, and exact catalogue facts.",
      ar: "إجابات سريعة عن أكواد المقررات والساعات المعتمدة والمتطلبات والحقائق المباشرة من الكتالوج.",
    },
    bestFor: [
      { en: "Course codes and names", ar: "أكواد وأسماء المقررات" },
      { en: "Credit hours", ar: "الساعات المعتمدة" },
      { en: "Prerequisites and corequisites", ar: "المتطلبات السابقة والمتزامنة" },
    ],
    dataUsed: [
      { en: "Course catalogue", ar: "كتالوج المقررات" },
      { en: "Recorded requirement rules", ar: "قواعد المتطلبات المسجلة" },
    ],
    example: {
      en: "What are the prerequisites for Artificial Intelligence?",
      ar: "ما متطلبات مقرر الذكاء الاصطناعي؟",
    },
    route: { en: "Structured Lookup", ar: "بحث منظم" },
    confidence: { en: "Exact record match", ar: "مطابقة مباشرة مع السجل" },
    classes: {
      card: "from-blue-500/18 via-cyan-400/10 to-transparent",
      icon: "bg-blue-500/12 text-blue-600 dark:text-blue-300",
      badge: "border-blue-500/25 bg-blue-500/10 text-blue-700 dark:text-blue-200",
      glow: "bg-blue-500",
      border: "border-blue-500/35",
    },
  },
  {
    id: "hybrid",
    icon: Layers3,
    title: { en: "Hybrid Retrieval Agent", ar: "وكيل الاسترجاع الهجين" },
    subtitle: {
      en: "Combines keyword and meaning-based search for course descriptions and open-ended topic questions.",
      ar: "يجمع بين البحث بالكلمات والمعنى للإجابة عن أوصاف المقررات والأسئلة المفتوحة حول موضوعاتها.",
    },
    bestFor: [
      { en: "Course descriptions", ar: "أوصاف المقررات" },
      { en: "Open-ended topic questions", ar: "أسئلة مفتوحة عن موضوعات المقررات" },
      { en: "Keyword + semantic search", ar: "بحث بالكلمات والمعنى" },
    ],
    dataUsed: [
      { en: "University keyword index", ar: "فهرس البحث الجامعي" },
      { en: "BGE-M3 semantic embeddings", ar: "التضمينات الدلالية لنموذج BGE-M3" },
    ],
    example: {
      en: "Describe the topics covered in AI312 in the Data Science program.",
      ar: "اشرح محتوى مقرر AI312 في برنامج علوم البيانات.",
    },
    route: { en: "Hybrid Retrieval", ar: "الاسترجاع الهجين" },
    confidence: { en: "Keyword + semantic evidence", ar: "أدلة من البحث بالكلمات والمعنى" },
    classes: {
      card: "from-cyan-500/18 via-blue-400/10 to-transparent",
      icon: "bg-cyan-500/12 text-cyan-600 dark:text-cyan-300",
      badge: "border-cyan-500/25 bg-cyan-500/10 text-cyan-700 dark:text-cyan-200",
      glow: "bg-cyan-500",
      border: "border-cyan-500/35",
    },
  },
  {
    id: "plan",
    icon: GraduationCap,
    title: { en: "Study Plan Agent", ar: "وكيل الخطة الدراسية" },
    subtitle: {
      en: "Reads programme structure by level and semester, then explains where a course belongs.",
      ar: "يقرأ هيكل البرنامج حسب المستوى والفصل الدراسي ويشرح مكان كل مقرر في الخطة.",
    },
    bestFor: [
      { en: "Level-by-level plans", ar: "الخطط حسب المستوى" },
      { en: "Semester course groups", ar: "مجموعات المقررات حسب الفصل" },
      { en: "Remaining plan preview", ar: "معاينة المتبقي من الخطة" },
    ],
    dataUsed: [
      { en: "Official study plans", ar: "الخطط الدراسية الرسمية" },
      { en: "Programme notes", ar: "ملاحظات البرنامج" },
    ],
    example: {
      en: "Show me the Level 2 study plan for Data Science.",
      ar: "اعرض خطة المستوى الثاني لبرنامج علوم البيانات.",
    },
    route: { en: "Structured Lookup", ar: "بحث منظم" },
    confidence: { en: "Programme-plan grounded", ar: "مبني على خطة البرنامج" },
    classes: {
      card: "from-emerald-500/18 via-cyan-400/10 to-transparent",
      icon: "bg-emerald-500/12 text-emerald-600 dark:text-emerald-300",
      badge: "border-emerald-500/25 bg-emerald-500/10 text-emerald-700 dark:text-emerald-200",
      glow: "bg-emerald-500",
      border: "border-emerald-500/35",
    },
  },
  {
    id: "progress",
    icon: LineChart,
    title: { en: "Student Progress Agent", ar: "وكيل تقدم الطالب" },
    subtitle: {
      en: "Uses the logged-in student's synthetic academic record for passed, failed, current, and remaining courses.",
      ar: "يستخدم السجل الأكاديمي التجريبي للطالب المسجل لعرض المقررات المجتازة والراسبة والحالية والمتبقية.",
    },
    bestFor: [
      { en: "Passed and failed courses", ar: "المقررات المجتازة والراسبة" },
      { en: "Current enrolments", ar: "المقررات الحالية" },
      { en: "Personal remaining plan", ar: "الخطة المتبقية للطالب" },
    ],
    dataUsed: [
      { en: "Authenticated student record", ar: "سجل الطالب المسجل" },
      { en: "Academic database", ar: "قاعدة البيانات الأكاديمية" },
    ],
    example: {
      en: "Which courses are still remaining for me?",
      ar: "ما المقررات المتبقية لي؟",
    },
    route: { en: "Student Record + Lookup", ar: "سجل الطالب + البحث المنظم" },
    confidence: { en: "Scoped to signed-in student", ar: "مقيد بالطالب المسجل فقط" },
    classes: {
      card: "from-violet-500/18 via-blue-400/10 to-transparent",
      icon: "bg-violet-500/12 text-violet-600 dark:text-violet-300",
      badge: "border-violet-500/25 bg-violet-500/10 text-violet-700 dark:text-violet-200",
      glow: "bg-violet-500",
      border: "border-violet-500/35",
    },
  },
  {
    id: "planning",
    icon: BrainCircuit,
    title: { en: "Multi-step Planning Agent", ar: "وكيل التخطيط متعدد الخطوات" },
    subtitle: {
      en: "Coordinates multiple lookups when a question needs student progress, prerequisites, and study-plan context together.",
      ar: "ينسق أكثر من عملية بحث عندما يحتاج السؤال إلى تقدم الطالب والمتطلبات والخطة الدراسية معًا.",
    },
    bestFor: [
      { en: "Multi-step academic questions", ar: "الأسئلة الأكاديمية متعددة الخطوات" },
      { en: "Requirement checks", ar: "فحص المتطلبات المسجلة" },
      { en: "Planning next choices", ar: "تخطيط الاختيارات القادمة" },
    ],
    dataUsed: [
      { en: "Student record", ar: "سجل الطالب" },
      { en: "Course catalogue", ar: "كتالوج المقررات" },
      { en: "Study plan", ar: "الخطة الدراسية" },
    ],
    example: {
      en: "Can I take Machine Learning next based on my completed courses?",
      ar: "هل يمكنني دراسة تعلم الآلة لاحقًا بناءً على مقرراتي المجتازة؟",
    },
    route: { en: "Agentic RAG", ar: "استرجاع وكيل متعدد الخطوات" },
    confidence: { en: "Multi-source reasoning", ar: "استدلال من أكثر من مصدر" },
    classes: {
      card: "from-amber-500/18 via-cyan-400/10 to-transparent",
      icon: "bg-amber-500/12 text-amber-600 dark:text-amber-300",
      badge: "border-amber-500/25 bg-amber-500/10 text-amber-700 dark:text-amber-200",
      glow: "bg-amber-500",
      border: "border-amber-500/35",
    },
  },
];

const statusItems = [
  {
    icon: SearchCheck,
    label: { en: "Structured Lookup", ar: "البحث المنظم" },
    status: { en: "Active", ar: "نشط" },
    tone: "text-emerald-600 dark:text-emerald-300",
  },
  {
    icon: Layers3,
    label: { en: "Hybrid Retrieval", ar: "الاسترجاع الهجين" },
    status: { en: "Active", ar: "نشط" },
    tone: "text-cyan-600 dark:text-cyan-300",
  },
  {
    icon: BrainCircuit,
    label: { en: "Agentic RAG", ar: "استرجاع وكيل" },
    status: { en: "Model folder required", ar: "يتطلب مجلد النموذج المحلي" },
    tone: "text-amber-600 dark:text-amber-300",
  },
  {
    icon: LockKeyhole,
    label: { en: "Student Record", ar: "سجل الطالب" },
    status: { en: "Authenticated only", ar: "للطالب المسجل فقط" },
    tone: "text-violet-600 dark:text-violet-300",
  },
];

const pipeline = [
  { icon: MessageSquareText, label: { en: "Question", ar: "السؤال" } },
  { icon: Route, label: { en: "Route", ar: "تحديد المسار" } },
  { icon: Database, label: { en: "Records", ar: "السجلات" } },
  { icon: ShieldCheck, label: { en: "Grounding", ar: "التحقق من المصدر" } },
  { icon: Sparkles, label: { en: "Answer", ar: "الإجابة" } },
];

export function AcademicAgentsCommandCentre() {
  const { lang } = usePrefs();
  const ar = lang === "ar";
  const [activeId, setActiveId] = useState<AgentId>("hybrid");

  const activeAgent = useMemo(
    () => agents.find((agent) => agent.id === activeId) ?? agents[0]!,
    [activeId],
  );

  const tx = (text: LocalText) => (ar ? text.ar : text.en);

  const chatUrl = `/chat?prompt=${encodeURIComponent(tx(activeAgent.example))}`;

  const copyPrompt = async () => {
    try {
      await navigator.clipboard.writeText(tx(activeAgent.example));
      toast.success(ar ? "تم نسخ السؤال التجريبي." : "Example prompt copied.");
    } catch {
      toast.error(ar ? "تعذر نسخ السؤال." : "Could not copy the prompt.");
    }
  };

  return (
    <div
      dir={ar ? "rtl" : "ltr"}
      className="min-h-full overflow-hidden bg-background text-foreground"
    >
      <section className="relative isolate border-b bg-hero px-4 py-8 text-navy-foreground sm:px-6 lg:px-8 lg:py-10">
        <div className="absolute inset-0 -z-10 opacity-35 [background-image:linear-gradient(to_right,rgba(255,255,255,.12)_1px,transparent_1px),linear-gradient(to_bottom,rgba(255,255,255,.1)_1px,transparent_1px)] [background-size:46px_46px]" />
        <div className="absolute -left-20 top-10 -z-10 h-64 w-64 rounded-full bg-cyan/20 blur-3xl" />
        <div className="absolute -right-20 bottom-0 -z-10 h-72 w-72 rounded-full bg-electric/30 blur-3xl" />

        <div className="mx-auto grid max-w-7xl gap-6 lg:grid-cols-[minmax(0,1.1fr)_minmax(360px,.9fr)] lg:items-center">
          <div>
            <div className="mb-6 inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/8 px-3 py-1.5 text-xs font-semibold text-cyan shadow-glow backdrop-blur">
              <span className="relative flex h-2 w-2">
                <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-cyan opacity-70" />
                <span className="relative inline-flex h-2 w-2 rounded-full bg-cyan" />
              </span>
              {ar ? "مركز تشغيل الوكلاء الأكاديميين" : "Academic Agent Command Centre"}
            </div>

            <div className="flex items-start gap-4">
              <div className="hidden rounded-3xl border border-white/10 bg-white/8 p-3 shadow-glow backdrop-blur sm:block">
                <LogoMark className="h-14 w-14" />
              </div>
              <div>
                <h1 className="max-w-4xl text-3xl font-black leading-tight tracking-tight sm:text-5xl lg:text-6xl">
                  {ar
                    ? "كل سؤال أكاديمي له المسار الصحيح."
                    : "Every academic question gets the right route."}
                </h1>
                <p className="mt-5 max-w-2xl text-sm leading-7 text-navy-foreground/78 sm:text-base">
                  {ar
                    ? "سمستر لا يجيب بنفس الطريقة على كل شيء. يختار بين البحث المنظم، الاسترجاع الهجين، وسير العمل متعدد الخطوات حسب نوع السؤال والبيانات المطلوبة."
                    : "SEMSTER does not answer everything the same way. It chooses structured lookup, hybrid retrieval, or multi-step agentic workflows depending on the question and the data needed."}
                </p>
              </div>
            </div>

            <div className="mt-7 flex flex-wrap gap-2.5">
              {statusItems.map((item) => {
                const Icon = item.icon;
                return (
                  <div
                    key={tx(item.label)}
                    className="rounded-2xl border border-white/12 bg-white/8 px-3.5 py-3 backdrop-blur transition hover:bg-white/12"
                  >
                    <div className="flex items-center gap-2">
                      <Icon className={cn("h-4 w-4", item.tone)} />
                      <span className="text-xs font-semibold text-navy-foreground">
                        {tx(item.label)}
                      </span>
                    </div>
                    <p className="mt-1 text-[0.68rem] text-navy-foreground/58">{tx(item.status)}</p>
                  </div>
                );
              })}
            </div>
          </div>

          <div className="rounded-[2rem] border border-white/14 bg-white/9 p-4 shadow-glow backdrop-blur-xl">
            <div className="rounded-[1.5rem] border border-white/10 bg-navy/45 p-4">
              <div className="mb-4 flex items-center justify-between gap-3">
                <div>
                  <p className="text-xs font-semibold uppercase tracking-[0.2em] text-cyan">
                    {ar ? "المسار الحي" : "Live route"}
                  </p>
                  <h2 className="mt-1 text-xl font-bold">{tx(activeAgent.route)}</h2>
                </div>
                <div
                  className={cn(
                    "grid h-12 w-12 place-items-center rounded-2xl",
                    activeAgent.classes.icon,
                  )}
                >
                  <activeAgent.icon className="h-6 w-6" />
                </div>
              </div>

              <div className="space-y-3">
                {pipeline.map((step, index) => {
                  const Icon = step.icon;
                  const active =
                    index <= (activeId === "planning" ? 4 : activeId === "progress" ? 3 : 2);
                  return (
                    <div key={tx(step.label)} className="relative flex items-center gap-3">
                      {index < pipeline.length - 1 && (
                        <span
                          className={cn(
                            "absolute top-9 h-6 w-px bg-white/12",
                            ar ? "right-4" : "left-4",
                            active && "bg-cyan/45",
                          )}
                        />
                      )}
                      <div
                        className={cn(
                          "relative z-10 grid h-8 w-8 place-items-center rounded-xl border border-white/10 bg-white/8 text-navy-foreground/60",
                          active &&
                            "border-cyan/35 bg-cyan/12 text-cyan shadow-[0_0_22px_rgba(56,213,255,.18)]",
                        )}
                      >
                        <Icon className="h-4 w-4" />
                      </div>
                      <div className="min-w-0 flex-1 rounded-xl border border-white/8 bg-white/[0.04] px-3 py-2">
                        <p className="text-sm font-semibold">{tx(step.label)}</p>
                        <p className="mt-0.5 truncate text-xs text-navy-foreground/55">
                          {index === 1
                            ? tx(activeAgent.route)
                            : index === 2
                              ? activeAgent.dataUsed.map(tx).join(ar ? "، " : ", ")
                              : ar
                                ? "خطوة موثقة في سير الإجابة"
                                : "Grounded step in the answer flow"}
                        </p>
                      </div>
                    </div>
                  );
                })}
              </div>

              <div className="mt-4 rounded-2xl border border-cyan/20 bg-cyan/10 p-3">
                <p className="text-xs font-semibold text-cyan">
                  {ar ? "قاعدة الأمان" : "Safety rule"}
                </p>
                <p className="mt-1 text-sm leading-6 text-navy-foreground/75">
                  {ar
                    ? "إذا لم تكن القاعدة أو المعلومة موجودة في السجلات المتاحة، يوضح سمستر أنها غير متاحة بدلًا من التخمين."
                    : "If a rule or fact is not available in the connected records, SEMSTER says it is unavailable instead of guessing."}
                </p>
              </div>
            </div>
          </div>
        </div>
      </section>

      <section className="mx-auto grid max-w-7xl gap-6 px-4 py-6 sm:px-6 lg:grid-cols-[minmax(0,1fr)_390px] lg:px-8 lg:py-8">
        <div className="space-y-5">
          <div className="grid gap-4 md:grid-cols-2">
            {agents.map((agent) => {
              const Icon = agent.icon;
              const selected = agent.id === activeId;

              return (
                <button
                  key={agent.id}
                  type="button"
                  onClick={() => setActiveId(agent.id)}
                  className={cn(
                    "group relative overflow-hidden rounded-[1.65rem] border bg-card p-5 text-start shadow-soft transition duration-300 hover:-translate-y-1 hover:shadow-glow focus:outline-none focus:ring-2 focus:ring-ring",
                    selected ? agent.classes.border : "border-border hover:border-primary/25",
                  )}
                >
                  <div
                    className={cn(
                      "absolute inset-0 bg-gradient-to-br opacity-0 transition group-hover:opacity-100",
                      agent.classes.card,
                      selected && "opacity-100",
                    )}
                  />
                  <div className="relative">
                    <div className="mb-4 flex items-start justify-between gap-3">
                      <div
                        className={cn(
                          "grid h-12 w-12 place-items-center rounded-2xl",
                          agent.classes.icon,
                        )}
                      >
                        <Icon className="h-6 w-6" />
                      </div>
                      <span
                        className={cn(
                          "rounded-full border px-2.5 py-1 text-[0.68rem] font-bold",
                          agent.classes.badge,
                        )}
                      >
                        {tx(agent.route)}
                      </span>
                    </div>

                    <h3 className="text-xl font-bold tracking-tight">{tx(agent.title)}</h3>
                    <p className="mt-2 min-h-14 text-sm leading-6 text-muted-foreground">
                      {tx(agent.subtitle)}
                    </p>

                    <div className="mt-4 flex flex-wrap gap-2">
                      {agent.bestFor.slice(0, 2).map((item) => (
                        <span
                          key={tx(item)}
                          className="rounded-full border bg-background/60 px-2.5 py-1 text-[0.72rem] text-muted-foreground"
                        >
                          {tx(item)}
                        </span>
                      ))}
                    </div>

                    <div className="mt-5 flex items-center justify-between border-t pt-4">
                      <span className="text-xs font-semibold text-muted-foreground">
                        {tx(agent.confidence)}
                      </span>
                      <ArrowRight
                        className={cn(
                          "h-4 w-4 transition group-hover:translate-x-1",
                          ar && "rotate-180 group-hover:-translate-x-1",
                        )}
                      />
                    </div>
                  </div>
                </button>
              );
            })}
          </div>

          <div className="rounded-[1.75rem] border bg-card p-5 shadow-soft">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <p className="text-xs font-bold uppercase tracking-[0.18em] text-primary">
                  {ar ? "سؤال تجريبي" : "Example prompt"}
                </p>
                <h2 className="mt-2 text-2xl font-bold">{tx(activeAgent.title)}</h2>
              </div>
              <div className="flex flex-wrap gap-2">
                <span
                  className={cn(
                    "rounded-full border px-3 py-1.5 text-xs font-bold",
                    activeAgent.classes.badge,
                  )}
                >
                  {tx(activeAgent.route)}
                </span>
                <span className="rounded-full border px-3 py-1.5 text-xs font-semibold text-muted-foreground">
                  {tx(activeAgent.confidence)}
                </span>
              </div>
            </div>

            <div className="mt-5 rounded-2xl border bg-muted/35 p-4">
              <p className="text-sm leading-7">{tx(activeAgent.example)}</p>
            </div>

            <div className="mt-4 flex flex-wrap gap-2">
              <button
                type="button"
                onClick={copyPrompt}
                className="inline-flex h-11 items-center gap-2 rounded-xl border bg-background px-4 text-sm font-semibold transition hover:bg-accent focus:outline-none focus:ring-2 focus:ring-ring"
              >
                <Clipboard className="h-4 w-4" />
                {ar ? "نسخ السؤال" : "Copy prompt"}
              </button>
              <Link
                to="/chat"
                search={{ prompt: tx(activeAgent.example) }}
                className="inline-flex h-11 items-center gap-2 rounded-xl bg-primary px-4 text-sm font-semibold text-primary-foreground transition hover:bg-primary/90 focus:outline-none focus:ring-2 focus:ring-ring"
              >
                <Zap className="h-4 w-4" />
                {ar ? "جرّبه في المحادثة" : "Try in chat"}
              </Link>
              <a
                href={chatUrl}
                className="inline-flex h-11 items-center gap-2 rounded-xl border border-primary/20 bg-primary/5 px-4 text-sm font-semibold text-primary transition hover:bg-primary/10 focus:outline-none focus:ring-2 focus:ring-ring"
              >
                {ar ? "فتح كرابط مباشر" : "Open direct link"}
              </a>
            </div>
          </div>
        </div>

        <aside className="space-y-5">
          <div className="rounded-[1.75rem] border bg-card p-5 shadow-soft">
            <div className="mb-4 flex items-center gap-3">
              <div
                className={cn(
                  "grid h-11 w-11 place-items-center rounded-2xl",
                  activeAgent.classes.icon,
                )}
              >
                <Network className="h-5 w-5" />
              </div>
              <div>
                <h2 className="font-bold">{ar ? "البيانات المستخدمة" : "Data used"}</h2>
                <p className="text-xs text-muted-foreground">
                  {ar ? "مصادر سير العمل الحالي" : "Sources for this workflow"}
                </p>
              </div>
            </div>

            <div className="space-y-2">
              {activeAgent.dataUsed.map((item) => (
                <div
                  key={tx(item)}
                  className="flex items-center gap-2 rounded-2xl border bg-muted/25 px-3 py-2.5"
                >
                  <CheckCircle2 className="h-4 w-4 text-success" />
                  <span className="text-sm font-medium">{tx(item)}</span>
                </div>
              ))}
            </div>

            <div className="mt-4 rounded-2xl border border-warning/25 bg-warning/10 p-3">
              <p className="text-xs font-bold text-warning">
                {ar ? "حدود النموذج الأولي" : "Prototype boundary"}
              </p>
              <p className="mt-1 text-xs leading-5 text-muted-foreground">
                {ar
                  ? "السجلات الطلابية الحالية تجريبية. فحص المتطلبات لا يعتبر موافقة تسجيل رسمية."
                  : "Current student records are synthetic. Requirement checks are not official registration approval."}
              </p>
            </div>
          </div>

          <div className="rounded-[1.75rem] border bg-card p-5 shadow-soft">
            <h2 className="font-bold">{ar ? "بطاقة مصدر نموذجية" : "Sample source card"}</h2>
            <p className="mt-1 text-xs text-muted-foreground">
              {ar
                ? "الشكل المقترح للمراجع داخل الإجابات."
                : "Recommended citation style inside answers."}
            </p>

            <div className="mt-4 overflow-hidden rounded-2xl border bg-background">
              <div className="border-b bg-muted/35 px-4 py-3">
                <div className="flex items-center justify-between gap-3">
                  <p className="text-sm font-bold">{ar ? "كتالوج المقررات" : "Course Catalogue"}</p>
                  <span
                    className={cn(
                      "rounded-full border px-2 py-0.5 text-[0.65rem] font-bold",
                      activeAgent.classes.badge,
                    )}
                  >
                    {tx(activeAgent.route)}
                  </span>
                </div>
                <p className="mt-1 text-xs text-muted-foreground">
                  {ar ? "برنامج علوم البيانات • المستوى ٢" : "Data Science programme • Level 2"}
                </p>
              </div>
              <div className="p-4">
                <p className="text-sm leading-6 text-muted-foreground">
                  {ar
                    ? "تعرض بطاقة المصدر اسم المستند ونوعه والبرنامج والمقتطف المستخدم، حتى يعرف الطالب لماذا كانت الإجابة موثوقة."
                    : "A source card shows the document name, type, programme, and snippet used, so the student knows why the answer is trusted."}
                </p>
              </div>
            </div>
          </div>

          <div className="rounded-[1.75rem] border bg-card p-5 shadow-soft">
            <h2 className="font-bold">{ar ? "أفضل استخدام" : "Best used for"}</h2>
            <div className="mt-4 space-y-2">
              {activeAgent.bestFor.map((item) => (
                <div key={tx(item)} className="flex items-start gap-2 text-sm">
                  <span className={cn("mt-1.5 h-2 w-2 rounded-full", activeAgent.classes.glow)} />
                  <span>{tx(item)}</span>
                </div>
              ))}
            </div>
          </div>
        </aside>
      </section>
    </div>
  );
}
