import { useId } from "react";

import { cn } from "@/lib/utils";

type LogoMarkProps = {
  className?: string;
  label?: string;
};

export function LogoMark({ className, label = "SEMSTER" }: LogoMarkProps) {
  const gradientId = useId();
  const glowId = useId();

  return (
    <svg
      viewBox="0 0 48 48"
      role="img"
      aria-label={`${label} logo mark`}
      className={cn("h-9 w-9 shrink-0", className)}
    >
      <defs>
        <linearGradient
          id={gradientId}
          x1="7"
          y1="5"
          x2="42"
          y2="43"
          gradientUnits="userSpaceOnUse"
        >
          <stop offset="0" stopColor="var(--cyan)" />
          <stop offset="0.45" stopColor="var(--electric)" />
          <stop offset="1" stopColor="oklch(0.62 0.21 278)" />
        </linearGradient>
        <radialGradient
          id={glowId}
          cx="0"
          cy="0"
          r="1"
          gradientUnits="userSpaceOnUse"
          gradientTransform="translate(15 12) rotate(48) scale(34)"
        >
          <stop stopColor="white" stopOpacity="0.38" />
          <stop offset="1" stopColor="white" stopOpacity="0" />
        </radialGradient>
      </defs>

      <rect x="3" y="3" width="42" height="42" rx="14" fill={`url(#${gradientId})`} />
      <rect x="3" y="3" width="42" height="42" rx="14" fill={`url(#${glowId})`} />
      <rect
        x="3.75"
        y="3.75"
        width="40.5"
        height="40.5"
        rx="13.25"
        fill="none"
        stroke="white"
        strokeOpacity="0.18"
        strokeWidth="1.5"
      />

      <path
        d="M16.4 14.2h15.2c1.35 0 2.42 1.1 2.42 2.45 0 .72-.32 1.4-.86 1.87L21.2 28.9c-.62.55-.23 1.58.6 1.58h11.38"
        fill="none"
        stroke="var(--navy)"
        strokeWidth="4.2"
        strokeLinecap="round"
        strokeLinejoin="round"
        opacity="0.9"
      />

      <path
        d="M15.55 13.92 24 9.75l8.45 4.17L24 18.1l-8.45-4.18Z"
        fill="var(--navy)"
        opacity="0.96"
      />
      <path
        d="M19.2 17.55v3.3c0 1.42 2.14 2.58 4.8 2.58s4.8-1.16 4.8-2.58v-3.3"
        fill="none"
        stroke="var(--navy)"
        strokeWidth="2.1"
        strokeLinecap="round"
        opacity="0.72"
      />

      <circle cx="35.3" cy="18.2" r="2.05" fill="white" fillOpacity="0.95" />
      <circle cx="35.3" cy="18.2" r="0.95" fill="var(--navy)" opacity="0.92" />
      <path
        d="M35.3 20.2v7.15"
        stroke="white"
        strokeOpacity="0.82"
        strokeWidth="1.5"
        strokeLinecap="round"
      />
      <circle cx="35.3" cy="29.2" r="2.55" fill="white" fillOpacity="0.95" />
      <circle cx="35.3" cy="29.2" r="1.05" fill="var(--navy)" opacity="0.92" />

      <circle cx="13.8" cy="32.9" r="2.1" fill="white" fillOpacity="0.92" />
      <path
        d="M15.7 32.4c3.1-.72 5.28-2.05 6.62-4"
        stroke="white"
        strokeOpacity="0.62"
        strokeWidth="1.25"
        strokeLinecap="round"
      />
    </svg>
  );
}

type LogoProps = {
  className?: string;
  light?: boolean;
  compact?: boolean;
};

export function Logo({ className, light = false, compact = false }: LogoProps) {
  return (
    <div className={cn("flex items-center gap-2.5", className)}>
      <LogoMark />
      {!compact && (
        <div className="leading-none">
          <span
            className={cn(
              "font-display text-lg font-bold tracking-[0.15em]",
              light ? "text-navy-foreground" : "text-foreground",
            )}
          >
            SEMSTER
          </span>
          <span
            className={cn(
              "mt-1 block text-[0.58rem] font-semibold uppercase tracking-[0.22em]",
              light ? "text-navy-foreground/55" : "text-muted-foreground",
            )}
          >
            Academic AI
          </span>
        </div>
      )}
    </div>
  );
}
