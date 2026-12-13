import { useCallback, useEffect, useState } from "react";
import {
  Activity,
  BrainCircuit,
  Database,
  Layers3,
  MessagesSquare,
  Package,
  RefreshCw,
  SearchCheck,
  Server,
  Sparkles,
  type LucideIcon,
} from "lucide-react";

import { usePrefs } from "@/lib/semster-store";
import { cn } from "@/lib/utils";

export type HealthCapability = {
  key: string;
  ok: boolean;
  detail?: string;
};

export type HealthResponse = {
  status: "ready" | "starting" | "ok" | "degraded" | "down";
  version?: string;
  uptime_s?: number;
  rag_mode?: "structured_only" | "hybrid" | "full_agentic";
  capabilities: HealthCapability[];
};

const LABELS: Record<string, { icon: LucideIcon; en: string; ar: string }> = {
  api: { icon: Server, en: "Backend API", ar: "واجهة الخادم" },
  academic_db: { icon: Database, en: "Academic database", ar: "قاعدة البيانات الأكاديمية" },
  chat_db: { icon: MessagesSquare, en: "Chat history database", ar: "قاعدة سجل المحادثات" },
  structured_lookup: { icon: SearchCheck, en: "Structured Lookup", ar: "البحث المنظم" },
  hybrid_index: { icon: Layers3, en: "Hybrid retrieval index", ar: "فهرس الاسترجاع الهجين" },
  bge_m3: { icon: Package, en: "BGE-M3 local model", ar: "نموذج BGE-M3 المحلي" },
  chat_model: { icon: Sparkles, en: "Muse Spark chat model", ar: "نموذج المحادثة Muse Spark" },
  agentic_rag: { icon: BrainCircuit, en: "Agentic RAG", ar: "الاسترجاع الوكيل" },
};

const API_BASE = (
  import.meta.env["VITE_API_BASE_URL"] ??
  import.meta.env["VITE_RAG_API_URL"] ??
  ""
).replace(/\/$/u, "");
const HEALTH_URL = `${API_BASE}/api/health`;

export function SystemHealthCard({ className }: { className?: string }) {
  const { lang } = usePrefs();
  const ar = lang === "ar";
  const [data, setData] = useState<HealthResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(HEALTH_URL, { credentials: "include" });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      setData((await res.json()) as HealthResponse);
    } catch (e) {
      setError(e instanceof Error ? e.message : "unknown");
      setData(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
    const id = window.setInterval(() => void load(), 60_000);
    return () => window.clearInterval(id);
  }, [load]);

  const overall = error
    ? "down"
    : data?.status === "ready" || data?.status === "ok"
      ? "ok"
      : data?.status === "starting"
        ? "degraded"
        : (data?.status ?? "degraded");
  const overallTone =
    overall === "ok"
      ? "bg-success/12 text-success border-success/25"
      : overall === "degraded"
        ? "bg-warning/12 text-warning border-warning/25"
        : "bg-destructive/12 text-destructive border-destructive/25";

  const overallLabel =
    overall === "ok"
      ? ar
        ? "كل المكونات تعمل"
        : "All systems active"
      : overall === "degraded"
        ? ar
          ? "يعمل جزئيًا"
          : "Partially available"
        : ar
          ? "الخادم غير متاح"
          : "Backend unreachable";

  return (
    <section className={cn("rounded-[1.75rem] border bg-card p-5 shadow-soft", className)}>
      <div className="flex items-start justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="grid h-11 w-11 place-items-center rounded-2xl bg-primary/10 text-primary">
            <Activity className="h-5 w-5" />
          </div>
          <div>
            <h2 className="font-bold">{ar ? "حالة النظام" : "System status"}</h2>
            <p className="text-xs text-muted-foreground">
              {data?.rag_mode
                ? ar
                  ? `وضع الاسترجاع: ${data.rag_mode}`
                  : `Retrieval mode: ${data.rag_mode}`
                : ar
                  ? "قراءة مباشرة من الخادم"
                  : "Live read from the backend"}
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={() => void load()}
          aria-label={ar ? "تحديث" : "Refresh"}
          className="grid h-9 w-9 place-items-center rounded-xl border transition hover:bg-accent focus:outline-none focus:ring-2 focus:ring-ring"
        >
          <RefreshCw className={cn("h-4 w-4", loading && "animate-spin")} />
        </button>
      </div>

      <div
        className={cn(
          "mt-4 inline-flex items-center gap-2 rounded-full border px-3 py-1 text-xs font-bold",
          overallTone,
        )}
      >
        <span className="relative flex h-2 w-2">
          {overall === "ok" && (
            <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-current opacity-60" />
          )}
          <span className="relative inline-flex h-2 w-2 rounded-full bg-current" />
        </span>
        {overallLabel}
      </div>

      <ul className="mt-4 space-y-2">
        {(
          data?.capabilities ??
          Object.keys(LABELS).map<HealthCapability>((key) => ({ key, ok: false }))
        ).map((cap) => {
          const label = LABELS[cap.key] ?? { icon: Server, en: cap.key, ar: cap.key };
          const Icon = label.icon;
          const unknown = !data;
          return (
            <li
              key={cap.key}
              className="flex items-center gap-3 rounded-2xl border bg-muted/25 px-3 py-2.5"
            >
              <span
                className={cn(
                  "h-2.5 w-2.5 shrink-0 rounded-full",
                  unknown ? "bg-muted-foreground/40" : cap.ok ? "bg-success" : "bg-warning",
                )}
              />
              <Icon className="h-4 w-4 shrink-0 text-muted-foreground" />
              <span className="min-w-0 flex-1 truncate text-sm font-medium">
                {ar ? label.ar : label.en}
              </span>
              <span className="shrink-0 text-[0.68rem] font-semibold text-muted-foreground">
                {unknown
                  ? ar
                    ? "غير معروف"
                    : "Unknown"
                  : cap.ok
                    ? ar
                      ? "متاح"
                      : "Available"
                    : (cap.detail ?? (ar ? "غير متاح" : "Unavailable"))}
              </span>
            </li>
          );
        })}
      </ul>

      {error && (
        <p className="mt-3 text-xs text-muted-foreground">
          {ar ? `تعذر الوصول إلى الخادم (${error}).` : `Could not reach the backend (${error}).`}
        </p>
      )}
    </section>
  );
}
