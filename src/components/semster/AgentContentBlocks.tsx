import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Clipboard,
  Database,
  Info,
  Layers3,
  MessageSquareText,
  Network,
  Route,
  ShieldCheck,
  Sparkles,
  Wand2,
  type LucideIcon,
} from "lucide-react";
import { toast } from "sonner";

import {
  centralOrchestrator,
  localText,
  statusCopy,
  type AgentStatus,
  type Lang,
  type SemsterAgent,
} from "@/lib/semster-agents";
import { usePrefs } from "@/lib/semster-store";
import { cn } from "@/lib/utils";

function useLang(): Lang {
  const { lang } = usePrefs();
  return lang === "ar" ? "ar" : "en";
}

function tx(text: { en: string; ar: string }, lang: Lang) {
  return localText(text, lang);
}

export function AgentStatusPill({
  status,
  label,
  className,
}: {
  status: AgentStatus;
  label?: { en: string; ar: string } | undefined;
  className?: string | undefined;
}) {
  const lang = useLang();
  const copy = statusCopy[status];

  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[0.68rem] font-bold",
        copy.className,
        className,
      )}
      title={tx(copy.description, lang)}
    >
      <span className="relative flex h-2 w-2">
        {status === "live" && (
          <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-current opacity-50" />
        )}
        <span className="relative inline-flex h-2 w-2 rounded-full bg-current" />
      </span>
      {label ? tx(label, lang) : tx(copy.label, lang)}
    </span>
  );
}

export function AgentMetricStrip({ agent }: { agent: SemsterAgent }) {
  const lang = useLang();
  const metrics = [
    {
      icon: Sparkles,
      label: lang === "ar" ? "قدرات" : "Capabilities",
      value: String(agent.capabilities.length),
      helper: lang === "ar" ? "وظائف موضحة لهذا المسار" : "functions documented for this workflow",
    },
    {
      icon: Database,
      label: lang === "ar" ? "مصادر البيانات" : "Data sources",
      value: String(agent.dataSources.length),
      helper: lang === "ar" ? "مصادر يعتمد عليها المسار" : "sources used by this workflow",
    },
    {
      icon: MessageSquareText,
      label: lang === "ar" ? "أمثلة جاهزة" : "Example prompts",
      value: String(agent.examplePrompts[lang].length),
      helper: lang === "ar" ? "أسئلة يمكن تجربتها" : "questions ready to try",
    },
  ];

  return (
    <div className="grid gap-3 sm:grid-cols-3">
      {metrics.map((metric) => {
        const Icon = metric.icon;
        return (
          <div
            key={metric.label}
            className="rounded-2xl border bg-card/70 p-4 shadow-soft transition hover:-translate-y-0.5 hover:border-primary/30 hover:shadow-glow"
          >
            <div className="flex items-center justify-between gap-3">
              <div className={cn("grid h-10 w-10 place-items-center rounded-xl", agent.accent.soft, agent.accent.text)}>
                <Icon className="h-5 w-5" />
              </div>
              <span className="text-2xl font-black">{metric.value}</span>
            </div>
            <p className="mt-3 text-sm font-bold">{metric.label}</p>
            <p className="mt-1 text-xs leading-5 text-muted-foreground">{metric.helper}</p>
          </div>
        );
      })}
    </div>
  );
}

export function AgentCapabilityGrid({ agent }: { agent: SemsterAgent }) {
  const lang = useLang();

  return (
    <section className="rounded-[1.75rem] border bg-card p-5 shadow-soft">
      <div className="mb-5 flex items-start justify-between gap-4">
        <div>
          <p className={cn("text-xs font-bold uppercase tracking-[0.18em]", agent.accent.text)}>
            {lang === "ar" ? "قدرات هذا المسار" : "Workflow capabilities"}
          </p>
          <h2 className="mt-1 text-xl font-black">
            {lang === "ar" ? "ما الذي يستطيع فعله؟" : "What it can do"}
          </h2>
        </div>
        <div className={cn("rounded-2xl border px-3 py-2", agent.accent.border, agent.accent.soft)}>
          <agent.icon className={cn("h-5 w-5", agent.accent.text)} />
        </div>
      </div>

      <div className="grid gap-3 md:grid-cols-3">
        {agent.capabilities.map((capability, index) => (
          <article
            key={tx(capability.title, lang)}
            className="group rounded-2xl border bg-background/70 p-4 transition hover:-translate-y-1 hover:border-primary/30 hover:shadow-glow"
          >
            <div className="mb-4 flex items-center justify-between gap-3">
              <span className={cn("grid h-9 w-9 place-items-center rounded-xl text-sm font-black", agent.accent.soft, agent.accent.text)}>
                {String(index + 1).padStart(2, "0")}
              </span>
              <ArrowRight className={cn("h-4 w-4 text-muted-foreground transition group-hover:translate-x-1", lang === "ar" && "rotate-180 group-hover:-translate-x-1")} />
            </div>
            <h3 className="text-sm font-black">{tx(capability.title, lang)}</h3>
            <p className="mt-2 text-sm leading-6 text-muted-foreground">{tx(capability.description, lang)}</p>
          </article>
        ))}
      </div>
    </section>
  );
}

export function AgentPromptDock({
  agent,
  onPrompt,
}: {
  agent: SemsterAgent;
  onPrompt?: ((prompt: string) => void) | undefined;
}) {
  const lang = useLang();
  const prompts = agent.examplePrompts[lang];

  const copyPrompt = async (prompt: string) => {
    try {
      await navigator.clipboard.writeText(prompt);
      toast.success(lang === "ar" ? "تم نسخ السؤال." : "Prompt copied.");
    } catch {
      toast.error(lang === "ar" ? "تعذر نسخ السؤال." : "Could not copy prompt.");
    }
  };

  return (
    <section className="rounded-[1.75rem] border bg-card p-5 shadow-soft">
      <div className="mb-4 flex items-center justify-between gap-4">
        <div>
          <p className={cn("text-xs font-bold uppercase tracking-[0.18em]", agent.accent.text)}>
          {lang === "ar" ? "أمثلة مناسبة" : "Example prompts"}
          </p>
          <h2 className="mt-1 text-xl font-black">
            {lang === "ar"
              ? agent.promptAction === "chat" ? "أسئلة يمكن إرسالها إلى سمستر AI" : "أمثلة للأهداف المتوقعة"
              : agent.promptAction === "chat" ? "Questions you can send to SEMSTER AI" : "Examples of the intended capability"}
          </h2>
        </div>
        <div className={cn("grid h-11 w-11 place-items-center rounded-2xl", agent.accent.soft, agent.accent.text)}>
          <Wand2 className="h-5 w-5" />
        </div>
      </div>

      <div className="space-y-3">
        {prompts.map((prompt, index) => (
          <div
            key={prompt}
            className="group flex flex-col gap-3 rounded-2xl border bg-background/70 p-4 transition hover:border-primary/30 sm:flex-row sm:items-center sm:justify-between"
          >
            <div className="flex min-w-0 items-start gap-3">
              <span className={cn("mt-0.5 grid h-7 w-7 shrink-0 place-items-center rounded-lg text-xs font-black", agent.accent.soft, agent.accent.text)}>
                {index + 1}
              </span>
              <p className="text-sm leading-6">{prompt}</p>
            </div>

            <div className="flex shrink-0 gap-2">
              <button
                type="button"
                onClick={() => void copyPrompt(prompt)}
                className="inline-flex h-9 items-center gap-1.5 rounded-xl border bg-background px-3 text-xs font-bold transition hover:bg-accent focus:outline-none focus:ring-2 focus:ring-ring"
              >
                <Clipboard className="h-3.5 w-3.5" />
                {lang === "ar" ? "نسخ" : "Copy"}
              </button>

              {onPrompt && (
                <button
                  type="button"
                  onClick={() => onPrompt(prompt)}
                  className="inline-flex h-9 items-center gap-1.5 rounded-xl bg-primary px-3 text-xs font-bold text-primary-foreground transition hover:bg-primary/90 focus:outline-none focus:ring-2 focus:ring-ring"
                >
                  <Sparkles className="h-3.5 w-3.5" />
                  {lang === "ar" ? "استخدم" : "Use"}
                </button>
              )}
            </div>
          </div>
        ))}
      </div>
    </section>
  );
}

export function AgentDataSourcesPanel({ agent }: { agent: SemsterAgent }) {
  const lang = useLang();

  return (
    <section className="rounded-[1.75rem] border bg-card p-5 shadow-soft">
      <div className="mb-4 flex items-center gap-3">
        <div className={cn("grid h-11 w-11 place-items-center rounded-2xl", agent.accent.soft, agent.accent.text)}>
          <Database className="h-5 w-5" />
        </div>
        <div>
          <h2 className="font-black">{lang === "ar" ? "مصادر البيانات" : "Data sources"}</h2>
          <p className="text-xs text-muted-foreground">
            {lang === "ar" ? "المصادر المتصلة حاليًا أو المطلوبة لتشغيل الميزة." : "Sources currently connected or needed for the feature."}
          </p>
        </div>
      </div>

      <div className="space-y-2">
        {agent.dataSources.map((source, index) => (
          <div key={tx(source, lang)} className="flex items-start gap-3 rounded-2xl border bg-muted/25 px-3 py-3">
            <span className={cn("mt-0.5 grid h-7 w-7 shrink-0 place-items-center rounded-lg text-xs font-black", agent.accent.soft, agent.accent.text)}>
              {index + 1}
            </span>
            <p className="pt-1 text-sm font-bold">{tx(source, lang)}</p>
          </div>
        ))}
      </div>
    </section>
  );
}

export function AgentCollaborationCard({ agent }: { agent: SemsterAgent }) {
  const lang = useLang();

  return (
    <section className="rounded-[1.75rem] border bg-card p-5 shadow-soft">
      <div className="mb-4 flex items-center gap-3">
        <div className={cn("grid h-11 w-11 place-items-center rounded-2xl", agent.accent.soft, agent.accent.text)}>
          <Network className="h-5 w-5" />
        </div>
        <div>
          <h2 className="font-black">{lang === "ar" ? "الارتباط بالميزات الأخرى" : "Connection to other features"}</h2>
          <p className="text-xs text-muted-foreground">
          {lang === "ar" ? "توضح البطاقة ما إذا كان هذا الربط يعمل حاليًا." : "This explains whether the connection is active today."}
          </p>
        </div>
      </div>

      <div className={cn("rounded-2xl border p-4", agent.accent.border, agent.accent.soft)}>
        <p className="text-sm leading-7">{tx(agent.collaboration, lang)}</p>
      </div>
    </section>
  );
}

export function AgentLimitationCard({ agent }: { agent: SemsterAgent }) {
  const lang = useLang();
  const status = statusCopy[agent.status];
  const Icon: LucideIcon = agent.status === "live" ? ShieldCheck : agent.status === "prototype" ? Info : AlertTriangle;

  return (
    <section className="rounded-[1.75rem] border bg-card p-5 shadow-soft">
      <div className="mb-4 flex items-center gap-3">
        <div className={cn("grid h-11 w-11 place-items-center rounded-2xl border", status.className)}>
          <Icon className="h-5 w-5" />
        </div>
        <div>
          <h2 className="font-black">{lang === "ar" ? "حالة التنفيذ والحدود" : "Implementation status and limits"}</h2>
          <p className="text-xs text-muted-foreground">{agent.statusLabel ? tx(agent.statusLabel, lang) : tx(status.description, lang)}</p>
        </div>
      </div>

      <div className="space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          <AgentStatusPill status={agent.status} label={agent.statusLabel} />
          <span className="inline-flex items-center gap-1.5 rounded-full border bg-background px-2.5 py-1 text-[0.68rem] font-bold text-muted-foreground">
            <Route className="h-3.5 w-3.5" />
            {tx(agent.route, lang)}
          </span>
        </div>

        <div className="rounded-2xl border border-warning/25 bg-warning/10 p-4">
          <p className="text-sm font-bold text-warning">{lang === "ar" ? "حدود هذا المسار" : "Workflow boundaries"}</p>
          <p className="mt-1 text-sm leading-6 text-muted-foreground">{tx(agent.limitation, lang)}</p>
        </div>
      </div>
    </section>
  );
}

export function AgentOutputPreview({ agent }: { agent: SemsterAgent }) {
  const lang = useLang();
  const statusText = `${tx(statusCopy[agent.status].label, lang)} — ${tx(agent.statusLabel, lang)}`;
  const previewItems = [
      {
      icon: ShieldCheck,
      title: lang === "ar" ? "حالة واضحة" : "Clear status",
      body: statusText,
    },
    {
      icon: Route,
      title: lang === "ar" ? "مكان الميزة" : "Feature location",
      body: agent.workspacePath ? tx(agent.route, lang) : lang === "ar" ? "لا توجد مساحة عمل متصلة بعد." : "No workspace is connected yet.",
    },
    {
      icon: MessageSquareText,
      title: lang === "ar" ? "تفاعل الأسئلة" : "Prompt interaction",
      body: agent.promptAction === "chat"
        ? lang === "ar" ? "يمكن إرسال الأسئلة المعروضة إلى محادثة سمستر AI." : "The listed prompts can be sent to SEMSTER AI chat."
        : lang === "ar" ? "الأمثلة للشرح والنسخ فقط؛ لا تشغّل ميزة غير متصلة." : "Examples are for reference and copying; they do not run an unconnected feature.",
    },
  ];

  return (
    <section className="rounded-[1.75rem] border bg-card p-5 shadow-soft">
      <div className="mb-5 flex items-center justify-between gap-4">
        <div>
          <p className={cn("text-xs font-bold uppercase tracking-[0.18em]", agent.accent.text)}>
            {lang === "ar" ? "شكل تجربة الوكيل" : "Agent experience"}
          </p>
          <h2 className="mt-1 text-xl font-black">
            {lang === "ar" ? "ما الذي يمكن للطالب استخدامه هنا؟" : "What the student can use here"}
          </h2>
        </div>
        <div className={cn("grid h-11 w-11 place-items-center rounded-2xl", agent.accent.soft, agent.accent.text)}>
          <CheckCircle2 className="h-5 w-5" />
        </div>
      </div>

      <div className="grid gap-3 md:grid-cols-3">
        {previewItems.map((item) => {
          const Icon = item.icon;
          return (
            <article key={item.title} className="rounded-2xl border bg-background/70 p-4">
              <div className={cn("mb-3 grid h-9 w-9 place-items-center rounded-xl", agent.accent.soft, agent.accent.text)}>
                <Icon className="h-4 w-4" />
              </div>
              <h3 className="text-sm font-black">{item.title}</h3>
              <p className="mt-2 text-sm leading-6 text-muted-foreground">{item.body}</p>
            </article>
          );
        })}
      </div>
    </section>
  );
}

export function OrchestratorFlowCard() {
  const lang = useLang();

  return (
    <section className="rounded-[1.75rem] border bg-card p-5 shadow-soft">
      <div className="mb-5 flex items-center justify-between gap-4">
        <div>
          <p className="text-xs font-bold uppercase tracking-[0.18em] text-primary">
            {lang === "ar" ? "مسار تنسيق الإجابة" : "Answer coordination"}
          </p>
          <h2 className="mt-1 text-xl font-black">{tx(centralOrchestrator.title, lang)}</h2>
          <p className="mt-2 max-w-3xl text-sm leading-6 text-muted-foreground">{tx(centralOrchestrator.tagline, lang)}</p>
        </div>
        <div className="hidden h-12 w-12 shrink-0 place-items-center rounded-2xl bg-primary/10 text-primary sm:grid">
          <centralOrchestrator.icon className="h-6 w-6" />
        </div>
      </div>

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {centralOrchestrator.flow.map((step, index) => {
          const Icon = step.icon;
          return (
            <article key={tx(step.title, lang)} className="relative overflow-hidden rounded-2xl border bg-background/70 p-4 transition hover:-translate-y-1 hover:border-primary/30 hover:shadow-glow">
              <div className="absolute -right-6 -top-6 h-20 w-20 rounded-full bg-primary/10 blur-2xl" />
              <div className="relative">
                <div className="mb-4 flex items-center justify-between">
                  <div className="grid h-10 w-10 place-items-center rounded-xl bg-primary/10 text-primary">
                    <Icon className="h-5 w-5" />
                  </div>
                  <span className="text-2xl font-black text-muted-foreground/25">{String(index + 1).padStart(2, "0")}</span>
                </div>
                <h3 className="text-sm font-black">{tx(step.title, lang)}</h3>
                <p className="mt-2 text-sm leading-6 text-muted-foreground">{tx(step.description, lang)}</p>
              </div>
            </article>
          );
        })}
      </div>
    </section>
  );
}

export function FullAgentDetailStack({
  agent,
  onPrompt,
}: {
  agent: SemsterAgent;
  onPrompt?: ((prompt: string) => void) | undefined;
}) {
  return (
    <div className="space-y-5">
      <AgentMetricStrip agent={agent} />
      <AgentCapabilityGrid agent={agent} />
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_380px]">
        <div className="space-y-5">
          <AgentPromptDock agent={agent} onPrompt={onPrompt} />
          <AgentOutputPreview agent={agent} />
        </div>
        <div className="space-y-5">
          <AgentDataSourcesPanel agent={agent} />
          <AgentCollaborationCard agent={agent} />
          <AgentLimitationCard agent={agent} />
        </div>
      </div>
    </div>
  );
}
