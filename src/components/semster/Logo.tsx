import { cn } from "@/lib/utils";

export function LogoMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 40 40" className={cn("h-9 w-9", className)} aria-hidden>
      <defs>
        <linearGradient id="smg" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="var(--electric)" />
          <stop offset="1" stopColor="var(--cyan)" />
        </linearGradient>
      </defs>
      <rect x="1" y="1" width="38" height="38" rx="11" fill="url(#smg)" />
      {/* mortarboard */}
      <path d="M8 16 20 10l12 6-12 6z" fill="var(--navy)" opacity=".92" />
      <path d="M13 19v5.5c0 2 3.2 3.8 7 3.8s7-1.8 7-3.8V19l-7 3.5z" fill="var(--navy)" opacity=".7" />
      {/* neural nodes */}
      <circle cx="32" cy="16" r="1.6" fill="var(--navy)" />
      <path d="M32 16v8" stroke="var(--navy)" strokeWidth="1.4" />
      <circle cx="32" cy="25.5" r="2" fill="var(--primary-foreground)" stroke="var(--navy)" strokeWidth="1.2" />
      <circle cx="20" cy="31.5" r="1.3" fill="var(--primary-foreground)" />
    </svg>
  );
}

export function Logo({ className, light }: { className?: string; light?: boolean }) {
  return (
    <div className={cn("flex items-center gap-2.5", className)}>
      <LogoMark />
      <span className={cn("font-display text-lg font-bold tracking-[0.18em]", light ? "text-navy-foreground" : "text-foreground")}>SEMSTER</span>
    </div>
  );
}
