import { cn } from "@/lib/utils";

type LogoMarkProps = {
  className?: string;
  label?: string;
};

export function LogoMark({ className, label = "SEMSTER" }: LogoMarkProps) {
  return (
    <span
      role="img"
      aria-label={`${label} logo mark`}
      className={cn(
        "inline-block h-9 w-9 shrink-0 rounded-[28%] bg-[#000619] bg-no-repeat",
        className,
      )}
      style={{
        backgroundImage: "url('/semster-logo.png')",
        backgroundSize: "183%",
        backgroundPosition: "center 16%",
      }}
    />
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
