import { useCallback, useEffect, useMemo, useState } from "react";
import { useNavigate } from "@tanstack/react-router";
import {
  Activity,
  ArrowRight,
  RefreshCw,
  Search,
  Server,
  ShieldCheck,
} from "lucide-react";

import {
  AgentStatusPill,
  FullAgentDetailStack,
  OrchestratorFlowCard,
} from "@/components/semster/AgentContentBlocks";
import {
  agentCategories,
  localText,
  semsterAgents,
  type AgentCategory,
  type AgentId,
  type Lang,
  type SemsterAgent,
} from "@/lib/semster-agents";
import { usePrefs } from "@/lib/semster-store";
import { cn } from "@/lib/utils";

type Capability = { key: string; ok: boolean; detail?: string | null };
type HealthResponse = {
  status: "ready" | "starting" | "ok" | "degraded" | "down";
  rag_mode?: string;
  capabilities: Capability[];
};
type HealthState = "loading" | "connected" | "unavailable";
type CategoryFilter = AgentCategory | "all";

const API_BASE = (
  import.meta.env["VITE_API_BASE_URL"] ??
  import.meta.env["VITE_RAG_API_URL"] ??
  ""
).replace(/\/$/u, "");

const DEPENDENCY_LABELS: Record<string, Record<Lang, string>> = {
  api: { en: "Backend API", ar: "خادم النظام" },
  academic_db: { en: "Academic database", ar: "قاعدة البيانات الأكاديمية" },
  chat_db: { en: "Chat history", ar: "سجل المحادثات" },
  structured_lookup: { en: "Structured Lookup", ar: "البحث المنظم" },
  hybrid_index: { en: "Hybrid index", ar: "فهرس البحث الهجين" },
  bge_m3: { en: "BGE-M3 model", ar: "نموذج BGE-M3" },
  chat_model: { en: "Chat model", ar: "نموذج المحادثة" },
  agentic_rag: { en: "Agentic RAG tools", ar: "أدوات RAG الوكيل" },
};

const filters: CategoryFilter[] = [
  "all",
  "academic_ai",
  "my_academics",
  "career_development",
  "university_updates",
];

export function AgentOSCommandCenter() {
  const { lang } = usePrefs();
  const ar = lang === "ar";
  const currentLang: Lang = ar ? "ar" : "en";
  const navigate = useNavigate();
  const [activeId, setActiveId] = useState<AgentId>("study-assistant");
  const [category, setCategory] = useState<CategoryFilter>("all");
  const [query, setQuery] = useState("");
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthState, setHealthState] = useState<HealthState>("loading");
  const [refreshing, setRefreshing] = useState(false);

  const loadHealth = useCallback(async () => {
    setRefreshing(true);
    try {
      const response = await fetch(`${API_BASE}/api/health`, { credentials: "include" });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      setHealth((await response.json()) as HealthResponse);
      setHealthState("connected");
    } catch {
      setHealth(null);
      setHealthState("unavailable");
    } finally {
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    void loadHealth();
  }, [loadHealth]);

  const visibleAgents = useMemo(() => {
    const normalizedQuery = query.trim().toLocaleLowerCase(currentLang === "ar" ? "ar" : "en");
    return semsterAgents.filter((agent) => {
      const matchesCategory = category === "all" || agent.category === category;
      const searchable = [
        agent.title.en,
        agent.title.ar,
        agent.subtitle.en,
        agent.subtitle.ar,
        agent.statusLabel.en,
        agent.statusLabel.ar,
        agent.capabilities.flatMap((capability) => [capability.title.en, capability.title.ar, capability.description.en, capability.description.ar]).join(" "),
        agent.dataSources.map((source) => `${source.en} ${source.ar}`).join(" "),
      ]
        .join(" ")
        .toLocaleLowerCase(currentLang === "ar" ? "ar" : "en");
      return matchesCategory && (!normalizedQuery || searchable.includes(normalizedQuery));
    });
  }, [category, currentLang, query]);

  const activeAgent: SemsterAgent | undefined =
    visibleAgents.find((agent) => agent.id === activeId) ?? visibleAgents[0];

  const liveCount = semsterAgents.filter((agent) => agent.status === "live").length;
  const prototypeCount = semsterAgents.filter((agent) => agent.status === "prototype").length;
  const integrationCount = semsterAgents.filter((agent) => agent.status === "integration_required").length;
  const readyCount = health?.capabilities.filter((capability) => capability.ok).length ?? 0;
  const healthText =
    healthState === "loading"
      ? ar ? "جارٍ فحص الخادم والخدمات المتصلة" : "Checking the backend and connected services"
      : healthState === "unavailable"
        ? ar ? "الخادم غير متاح الآن؛ حالة الخدمات غير مؤكدة" : "Backend unavailable; service state cannot be confirmed"
        : ar
          ? `متصل · ${readyCount} من ${health?.capabilities.length ?? 0} خدمات متاحة`
          : `Connected · ${readyCount} of ${health?.capabilities.length ?? 0} services available`;

  const usePrompt = (prompt: string) => {
    void navigate({ to: "/chat", search: { prompt } });
  };

  const tx = (text: { en: string; ar: string }) => localText(text, currentLang);

  return (
    <div dir={ar ? "rtl" : "ltr"} className="min-h-full overflow-hidden bg-background text-foreground">
      <section className="relative isolate border-b bg-hero px-4 py-8 text-navy-foreground sm:px-6 lg:px-8 lg:py-10">
        <div className="absolute inset-0 -z-10 opacity-35 [background-image:linear-gradient(to_right,rgba(255,255,255,.12)_1px,transparent_1px),linear-gradient(to_bottom,rgba(255,255,255,.1)_1px,transparent_1px)] [background-size:46px_46px]" />
        <div className="absolute -left-20 top-10 -z-10 h-64 w-64 rounded-full bg-cyan/20 blur-3xl" />
        <div className="absolute -right-20 bottom-0 -z-10 h-72 w-72 rounded-full bg-electric/30 blur-3xl" />

        <div className="mx-auto grid max-w-7xl gap-7 lg:grid-cols-[minmax(0,1fr)_minmax(300px,.62fr)] lg:items-end">
          <div>
            <div className="mb-5 inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/8 px-3 py-1.5 text-xs font-semibold text-cyan shadow-glow backdrop-blur">
              <Activity className="h-3.5 w-3.5" />
              {ar ? "مركز وكلاء سمستر AI" : "SEMSTER AI Agent Command Centre"}
            </div>
            <h1 className="max-w-4xl text-3xl font-black leading-tight tracking-tight sm:text-5xl">
              {ar ? "عشرة مجالات لمساعد أكاديمي واحد." : "Ten assistant areas. One academic workspace."}
            </h1>
            <p className="mt-4 max-w-3xl text-sm leading-7 text-navy-foreground/78 sm:text-base">
              {ar
                ? "استكشف الوكلاء العشرة وحالة كل ميزة ومصدرها. توضح الشارات ما هو متاح الآن، وما يزال نموذجًا أوليًا، وما يحتاج إلى تكامل."
                : "Explore all ten assistant areas, their current status, and their data sources. Badges distinguish working features, prototypes, and integrations that are still needed."}
            </p>
            <div className="mt-5 flex flex-wrap gap-2">
              <span className="rounded-full border border-emerald-300/20 bg-emerald-300/10 px-3 py-1.5 text-xs font-bold text-emerald-200">
                {ar ? `${liveCount} متاح` : `${liveCount} live`}
              </span>
              <span className="rounded-full border border-amber-300/20 bg-amber-300/10 px-3 py-1.5 text-xs font-bold text-amber-100">
                {ar ? `${prototypeCount} نموذج أولي` : `${prototypeCount} prototypes`}
              </span>
              <span className="rounded-full border border-sky-300/20 bg-sky-300/10 px-3 py-1.5 text-xs font-bold text-sky-100">
                {ar ? `${integrationCount} بانتظار التكامل` : `${integrationCount} integrations needed`}
              </span>
            </div>
          </div>

          <div className="rounded-[1.75rem] border border-white/15 bg-white/8 p-4 shadow-glow backdrop-blur-xl">
            <div className="flex items-start justify-between gap-3">
              <div className="flex items-start gap-3">
                <div className="grid h-10 w-10 shrink-0 place-items-center rounded-2xl bg-cyan/12 text-cyan">
                  {healthState === "connected" ? <ShieldCheck className="h-5 w-5" /> : <Server className="h-5 w-5" />}
                </div>
                <div>
                  <p className="text-sm font-bold">{ar ? "حالة خدمات SEMSTER" : "SEMSTER service health"}</p>
                  <p className="mt-1 text-xs leading-5 text-navy-foreground/70">{healthText}</p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => void loadHealth()}
                disabled={refreshing}
                aria-label={ar ? "تحديث الحالة" : "Refresh service status"}
                className="grid h-9 w-9 shrink-0 place-items-center rounded-xl border border-white/15 bg-white/8 transition hover:bg-white/15 focus:outline-none focus:ring-2 focus:ring-cyan disabled:opacity-60"
              >
                <RefreshCw className={cn("h-4 w-4", refreshing && "animate-spin")} />
              </button>
            </div>

            <div className="mt-4 flex flex-wrap gap-2">
              {(health?.capabilities ?? []).map((capability) => (
                <span
                  key={capability.key}
                  title={capability.detail ?? undefined}
                  className={cn(
                    "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[0.68rem] font-semibold",
                    capability.ok ? "border-success/25 bg-success/10 text-success" : "border-warning/25 bg-warning/10 text-warning",
                  )}
                >
                  <span className={cn("h-1.5 w-1.5 rounded-full", capability.ok ? "bg-success" : "bg-warning")} />
                  {DEPENDENCY_LABELS[capability.key]?.[currentLang] ?? capability.key}
                </span>
              ))}
              {healthState === "loading" && (
                <span className="rounded-full border border-white/15 bg-white/8 px-2.5 py-1 text-[0.68rem] text-navy-foreground/65">
                  {ar ? "جارٍ التحقق من الخدمات…" : "Checking services…"}
                </span>
              )}
              {healthState === "unavailable" && (
                <span className="rounded-full border border-warning/25 bg-warning/10 px-2.5 py-1 text-[0.68rem] font-semibold text-warning">
                  {ar ? "تعذر الاتصال بـ /api/health" : "Could not reach /api/health"}
                </span>
              )}
            </div>
          </div>
        </div>
      </section>

      <section className="mx-auto max-w-7xl space-y-6 px-4 py-6 sm:px-6 lg:px-8 lg:py-8">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <p className="text-xs font-bold uppercase tracking-[0.18em] text-primary">
              {ar ? "دليل الوكلاء" : "Agent directory"}
            </p>
            <h2 className="mt-1 text-2xl font-black">{ar ? "الوكلاء العشرة" : "All 10 agents"}</h2>
          </div>
          <label className="flex h-11 w-full max-w-sm items-center gap-2 rounded-xl border bg-card px-3 shadow-soft focus-within:ring-2 focus-within:ring-ring">
            <Search className="h-4 w-4 shrink-0 text-muted-foreground" />
            <input
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              aria-label={ar ? "ابحث عن وكيل" : "Search agents"}
              placeholder={ar ? "ابحث عن وكيل أو قدرة…" : "Search agents or capabilities…"}
              className="min-w-0 flex-1 bg-transparent text-sm outline-none placeholder:text-muted-foreground"
            />
          </label>
        </div>

        <div className="flex flex-wrap gap-2" role="group" aria-label={ar ? "تصفية حسب الفئة" : "Filter by category"}>
          {filters.map((filter) => {
            const selected = category === filter;
            const label = filter === "all" ? (ar ? "كل الوكلاء" : "All agents") : tx(agentCategories[filter].title);
            const count = filter === "all" ? semsterAgents.length : semsterAgents.filter((agent) => agent.category === filter).length;
            return (
              <button
                key={filter}
                type="button"
                aria-pressed={selected}
                onClick={() => setCategory(filter)}
                className={cn(
                  "inline-flex h-10 items-center gap-2 rounded-full border px-3.5 text-sm font-semibold transition focus:outline-none focus:ring-2 focus:ring-ring",
                  selected ? "border-primary bg-primary text-primary-foreground shadow-soft" : "bg-card text-muted-foreground hover:border-primary/35 hover:text-foreground",
                )}
              >
                {label}<span className={cn("rounded-full px-1.5 py-0.5 text-[0.68rem]", selected ? "bg-primary-foreground/15" : "bg-muted")}>{count}</span>
              </button>
            );
          })}
        </div>

        {visibleAgents.length > 0 ? (
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {visibleAgents.map((agent) => {
              const Icon = agent.icon;
              const selected = agent.id === activeAgent?.id;
              return (
                <button
                  key={agent.id}
                  type="button"
                  aria-pressed={selected}
                  onClick={() => setActiveId(agent.id)}
                  className={cn(
                    "group relative overflow-hidden rounded-[1.65rem] border bg-card p-5 text-start shadow-soft transition duration-300 hover:-translate-y-1 hover:shadow-glow focus:outline-none focus:ring-2 focus:ring-ring",
                    selected ? agent.accent.border : "border-border hover:border-primary/25",
                  )}
                >
                  <div className={cn("absolute inset-0 bg-gradient-to-br opacity-[0.07] transition group-hover:opacity-[0.14]", agent.accent.gradient, selected && "opacity-[0.14]")} />
                  <div className="relative">
                    <div className="mb-4 flex items-start justify-between gap-3">
                      <div className={cn("grid h-12 w-12 place-items-center rounded-2xl", agent.accent.soft, agent.accent.text)}>
                        <Icon className="h-6 w-6" />
                      </div>
                      <div className="flex flex-col items-end gap-2">
                        <span className="text-xs font-black tracking-[0.18em] text-muted-foreground/70">{agent.number}</span>
                        <AgentStatusPill status={agent.status} label={agent.statusLabel} />
                      </div>
                    </div>

                    <p className={cn("text-[0.68rem] font-bold uppercase tracking-[0.14em]", agent.accent.text)}>
                      {tx(agentCategories[agent.category].title)}
                    </p>
                    <h3 className="mt-1 text-lg font-black tracking-tight">{tx(agent.title)}</h3>
                    <p className="mt-2 min-h-12 text-sm leading-6 text-muted-foreground">{tx(agent.tagline)}</p>
                    <p className="mt-2 line-clamp-2 text-xs leading-5 text-muted-foreground/90">{tx(agent.subtitle)}</p>

                    <div className="mt-4 flex flex-wrap gap-2">
                      {agent.capabilities.slice(0, 2).map((capability) => (
                        <span key={tx(capability.title)} className="rounded-full border bg-background/75 px-2.5 py-1 text-[0.68rem] text-muted-foreground">
                          {tx(capability.title)}
                        </span>
                      ))}
                    </div>

                    <div className="mt-5 flex items-center justify-between border-t pt-4">
                      <span className="text-xs font-semibold text-muted-foreground">{tx(agent.route)}</span>
                      <ArrowRight className={cn("h-4 w-4 transition group-hover:translate-x-1", ar && "rotate-180 group-hover:-translate-x-1")} />
                    </div>
                  </div>
                </button>
              );
            })}
          </div>
        ) : (
          <div className="rounded-[1.5rem] border bg-card px-5 py-10 text-center">
            <Search className="mx-auto h-7 w-7 text-muted-foreground" />
            <h3 className="mt-3 font-bold">{ar ? "لا توجد وكلاء مطابقة" : "No agents match"}</h3>
            <p className="mt-1 text-sm text-muted-foreground">{ar ? "جرّب كلمة أخرى أو غيّر الفئة." : "Try another search or select a different category."}</p>
          </div>
        )}

        {activeAgent && (
          <section className="scroll-mt-6 space-y-5" aria-live="polite">
            <div className="flex flex-wrap items-center justify-between gap-4 rounded-[1.5rem] border bg-card px-5 py-4 shadow-soft">
              <div className="flex items-center gap-3">
                <div className={cn("grid h-11 w-11 place-items-center rounded-2xl", activeAgent.accent.soft, activeAgent.accent.text)}>
                  <activeAgent.icon className="h-5 w-5" />
                </div>
                <div>
                  <h2 className="font-black">{tx(activeAgent.title)}</h2>
                  <p className="text-xs text-muted-foreground">{tx(activeAgent.subtitle)}</p>
                </div>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <AgentStatusPill status={activeAgent.status} label={activeAgent.statusLabel} />
                {activeAgent.workspacePath && (
                  <a
                    href={activeAgent.workspacePath}
                    className="inline-flex h-9 items-center gap-2 rounded-xl bg-primary px-3 text-xs font-bold text-primary-foreground transition hover:bg-primary/90 focus:outline-none focus:ring-2 focus:ring-ring"
                  >
                    {ar ? "فتح مساحة العمل" : "Open workspace"}<ArrowRight className={cn("h-3.5 w-3.5", ar && "rotate-180")} />
                  </a>
                )}
                {activeAgent.relatedPaths.map((item) => (
                  <a
                    key={item.path}
                    href={item.path}
                    className="inline-flex h-9 items-center rounded-xl border bg-background px-3 text-xs font-bold text-muted-foreground transition hover:bg-accent hover:text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
                  >
                    {tx(item.label)}
                  </a>
                ))}
              </div>
            </div>
            <FullAgentDetailStack
              agent={activeAgent}
              onPrompt={activeAgent.promptAction === "chat" ? usePrompt : undefined}
            />
          </section>
        )}

        <OrchestratorFlowCard />
      </section>
    </div>
  );
}
