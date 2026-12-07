import type { ReactNode } from "react";
import { cn } from "@/lib/utils";
import type { CourseState } from "@/lib/semster-data";
import { useIsArabic } from "@/lib/i18n";

export function Card({ className, children }: { className?: string; children: ReactNode }) {
  return <div className={cn("rounded-2xl border bg-card p-5 shadow-soft", className)}>{children}</div>;
}

export function StatCard({ label, value, sub, icon, accent, delay = 0 }: { label: string; value: ReactNode; sub?: string; icon: ReactNode; accent?: boolean; delay?: number }) {
  return (
    <div style={{ animationDelay: `${delay}ms` }}
      className={cn("group animate-fade-up rounded-2xl border p-5 shadow-soft transition hover:-translate-y-0.5 hover:shadow-glow", accent ? "border-transparent bg-navy text-navy-foreground" : "bg-card")}>
      <div className="flex items-start justify-between">
        <p className={cn("text-sm", accent ? "text-navy-foreground/70" : "text-muted-foreground")}>{label}</p>
        <div className={cn("grid h-9 w-9 place-items-center rounded-xl transition group-hover:scale-110", accent ? "bg-brand text-navy" : "bg-accent text-accent-foreground")}>{icon}</div>
      </div>
      <p className="mt-3 font-display text-3xl font-bold">{value}</p>
      {sub && <p className={cn("mt-1 text-xs", accent ? "text-cyan" : "text-muted-foreground")}>{sub}</p>}
    </div>
  );
}

export function Bar({ value, className }: { value: number; className?: string }) {
  return (
    <div className={cn("h-2.5 overflow-hidden rounded-full bg-muted", className)}>
      <div className="h-full rounded-full bg-brand animate-grow" style={{ width: `${Math.min(100, value)}%` }} />
    </div>
  );
}

const stateStyle: Record<CourseState | "unverified", string> = {
  completed: "bg-success-soft text-success border-success/30",
  current: "bg-info-soft text-info border-info/30",
  upcoming: "bg-muted text-muted-foreground border-border",
  unverified: "bg-muted text-muted-foreground/70 border-dashed",
};
const stateLabel = { completed: "Completed", current: "In progress", upcoming: "Upcoming", unverified: "Unverified" };
export function StatePill({ state }: { state: CourseState | "unverified" }) {
  const ar = useIsArabic();
  const label = ar ? { completed: "مكتمل", current: "قيد الدراسة", upcoming: "قادم", unverified: "غير مؤكد" }[state] : stateLabel[state];
  return <span className={cn("inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-semibold", stateStyle[state])}><span className="h-1.5 w-1.5 rounded-full bg-current" />{label}</span>;
}
export const stateBorder: Record<CourseState, string> = { completed: "border-s-success", current: "border-s-info", upcoming: "border-s-border" };

export function EmptyState({ icon, title, body }: { icon: ReactNode; title: string; body: string }) {
  return (
    <div className="flex flex-col items-center justify-center rounded-2xl border border-dashed p-10 text-center">
      <div className="grid h-12 w-12 place-items-center rounded-2xl bg-accent text-accent-foreground">{icon}</div>
      <p className="mt-3 font-semibold">{title}</p>
      <p className="mt-1 max-w-sm text-sm text-muted-foreground">{body}</p>
    </div>
  );
}
