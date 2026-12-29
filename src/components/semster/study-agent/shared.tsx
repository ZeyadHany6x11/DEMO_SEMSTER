import { Fragment, type ReactNode } from "react";
import { cn } from "@/lib/utils";
import { fileTypeLabel } from "@/lib/study-agent/sample";

export function FileTypeBadge({ type, className }: { type: string; className?: string }) {
  const label = fileTypeLabel(type);
  const normalized = type.toLowerCase();
  const palette =
    normalized === "pdf"
      ? "bg-destructive/10 text-destructive"
      : normalized === "pptx" || normalized === "ppt"
        ? "bg-warning/20 text-foreground"
        : normalized === "docx" || normalized === "doc"
          ? "bg-info-soft text-info"
          : normalized === "xlsx" || normalized === "xls" || normalized === "csv"
            ? "bg-success-soft text-success"
            : "bg-accent text-accent-foreground";
  return (
    <span
      aria-hidden="true"
      className={cn(
        "grid h-10 w-10 shrink-0 place-items-center rounded-xl text-[10px] font-bold tracking-wide",
        palette,
        className,
      )}
    >
      {label}
    </span>
  );
}

export function ProgressRing({
  percent,
  size = 92,
  stroke = 9,
  className,
}: {
  percent: number;
  size?: number;
  stroke?: number;
  className?: string;
}) {
  const clamped = Math.max(0, Math.min(100, Math.round(Number.isFinite(percent) ? percent : 0)));
  const radius = (size - stroke) / 2;
  const circumference = 2 * Math.PI * radius;
  const dash = (clamped / 100) * circumference;
  return (
    <div className={cn("relative shrink-0", className)} style={{ width: size, height: size }}>
      <svg
        viewBox={`0 0 ${size} ${size}`}
        width={size}
        height={size}
        className="-rotate-90"
        aria-hidden="true"
      >
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke="var(--muted)"
          strokeWidth={stroke}
        />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke="var(--primary)"
          strokeWidth={stroke}
          strokeLinecap="round"
          strokeDasharray={`${dash} ${Math.max(0, circumference - dash)}`}
        />
      </svg>
      <div className="absolute inset-0 grid place-items-center">
        <span className="font-display text-lg font-bold">{clamped}%</span>
      </div>
      <span className="sr-only">{clamped}% complete</span>
    </div>
  );
}

export function StudyBadge({
  children,
  tone = "primary",
  className,
}: {
  children: ReactNode;
  tone?: "primary" | "success" | "warning" | "danger" | "muted" | "info";
  className?: string;
}) {
  const tones: Record<string, string> = {
    primary: "bg-primary/10 text-primary",
    success: "bg-success-soft text-success",
    warning: "bg-warning/15 text-foreground",
    danger: "bg-destructive/10 text-destructive",
    muted: "bg-muted text-muted-foreground",
    info: "bg-info-soft text-info",
  };
  const safeTone = tones[tone] ?? tones["primary"];
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-semibold",
        safeTone,
        className,
      )}
    >
      {children}
    </span>
  );
}
