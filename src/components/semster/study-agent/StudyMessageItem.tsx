import { useState, type ReactNode } from "react";
import {
  AlertTriangle,
  CheckCheck,
  Copy,
  Ellipsis,
  FileText,
  Lightbulb,
  Loader2,
  Sparkles,
  ThumbsDown,
  ThumbsUp,
  UserRound,
} from "lucide-react";
import { toast } from "sonner";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { formatClock } from "@/lib/study-agent/sample";
import type {
  StudyCitation,
  StudyEquation,
  StudyMessage,
  StudyView,
} from "@/lib/study-agent/types";
import { cn } from "@/lib/utils";
import { BackpropDiagram } from "./BackpropDiagram";
import { StudyArtifactCard } from "./StudyArtifactCard";
import { StudyMarkdown } from "./StudyMarkdown";
import { StudyBadge } from "./shared";

function TypingDots() {
  return (
    <span className="inline-flex items-center gap-1" aria-hidden="true">
      {[0, 1, 2].map((index) => (
        <span
          key={index}
          className="h-1.5 w-1.5 animate-bounce rounded-full bg-primary/60"
          style={{ animationDelay: `${index * 120}ms` }}
        />
      ))}
    </span>
  );
}

function EquationDisplay({ equation }: { equation: StudyEquation }) {
  const { latex, numerator, denominator, caption } = equation;
  const marker = numerator && denominator ? `${numerator}/${denominator}` : null;
  const markerIndex = marker ? latex.indexOf(marker) : -1;

  let formula: ReactNode;
  if (marker && numerator && denominator && markerIndex >= 0) {
    const before = latex.slice(0, markerIndex);
    const after = latex.slice(markerIndex + marker.length);
    formula = (
      <>
        {before ? <span>{before}</span> : null}
        <span className="mx-1 inline-flex flex-col items-center align-middle leading-none">
          <span className="px-1.5 text-[13px]">{numerator}</span>
          <span className="my-0.5 h-px w-full bg-foreground/70" />
          <span className="px-1.5 text-[13px]">{denominator}</span>
        </span>
        {after ? <span>{after}</span> : null}
      </>
    );
  } else {
    formula = <span>{latex}</span>;
  }

  return (
    <div className="mt-4">
      <div className="rounded-xl border border-primary/10 bg-primary/[0.05] px-4 py-3 text-center font-mono text-[15px] text-foreground">
        <span className="inline-flex items-center justify-center">{formula}</span>
      </div>
      {caption ? (
        <p className="mt-2 text-center text-xs leading-5 text-muted-foreground">{caption}</p>
      ) : null}
    </div>
  );
}

function citationLabel(citation: StudyCitation): string {
  const parts = [citation.file_name];
  if (citation.page) parts.push(`Page ${citation.page}`);
  else if (citation.slide) parts.push(`Slide ${citation.slide}`);
  else if (citation.section) parts.push(citation.section);
  return parts.join(" · ");
}

function StudyCitations({ citations }: { citations: StudyCitation[] }) {
  if (!citations.length) return null;
  return (
    <div className="flex min-w-0 flex-wrap items-center gap-x-2.5 gap-y-1">
      {citations.map((citation, index) => (
        <span
          key={`${citation.file_id ?? citation.file_name}-${citation.page ?? citation.slide ?? index}`}
          title={citation.snippet ?? undefined}
          className="inline-flex max-w-full items-center gap-1.5 text-xs font-semibold text-primary"
        >
          <FileText className="h-3.5 w-3.5 shrink-0" />
          <span className="truncate">
            {index === 0 ? "Source: " : ""}
            {citationLabel(citation)}
          </span>
        </span>
      ))}
    </div>
  );
}

function MessageActions({
  message,
  onOpenView,
}: {
  message: StudyMessage;
  onOpenView?: ((view: StudyView) => void) | undefined;
}) {
  const [feedback, setFeedback] = useState<"up" | "down" | undefined>(message.feedback);

  const copy = async () => {
    try {
      if (typeof navigator === "undefined" || !navigator.clipboard) {
        throw new Error("Clipboard unavailable");
      }
      await navigator.clipboard.writeText(message.content);
      toast.success("Answer copied to clipboard.");
    } catch {
      toast.error("Copy failed — your browser blocked clipboard access.");
    }
  };

  const toggleFeedback = (next: "up" | "down") => {
    setFeedback((current) => (current === next ? undefined : next));
  };

  return (
    <div className="flex shrink-0 items-center gap-0.5">
      <button
        type="button"
        aria-label="Helpful answer"
        aria-pressed={feedback === "up"}
        title="Mark helpful (this browser tab only)"
        onClick={() => toggleFeedback("up")}
        className={cn(
          "grid h-8 w-8 place-items-center rounded-lg text-muted-foreground transition hover:bg-muted hover:text-foreground",
          feedback === "up" && "bg-primary/10 text-primary",
        )}
      >
        <ThumbsUp className="h-[15px] w-[15px]" />
      </button>
      <button
        type="button"
        aria-label="Not helpful answer"
        aria-pressed={feedback === "down"}
        title="Mark not helpful (this browser tab only)"
        onClick={() => toggleFeedback("down")}
        className={cn(
          "grid h-8 w-8 place-items-center rounded-lg text-muted-foreground transition hover:bg-muted hover:text-foreground",
          feedback === "down" && "bg-primary/10 text-primary",
        )}
      >
        <ThumbsDown className="h-[15px] w-[15px]" />
      </button>
      <button
        type="button"
        aria-label="Copy answer"
        title="Copy answer"
        onClick={() => void copy()}
        className="grid h-8 w-8 place-items-center rounded-lg text-muted-foreground transition hover:bg-muted hover:text-foreground"
      >
        <Copy className="h-[15px] w-[15px]" />
      </button>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <button
            type="button"
            aria-label="More answer actions"
            className="grid h-8 w-8 place-items-center rounded-lg text-muted-foreground transition hover:bg-muted hover:text-foreground"
          >
            <Ellipsis className="h-[15px] w-[15px]" />
          </button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" className="w-48">
          <DropdownMenuLabel className="text-xs">Answer actions</DropdownMenuLabel>
          <DropdownMenuItem onSelect={() => void copy()}>
            <Copy className="h-4 w-4" /> Copy answer
          </DropdownMenuItem>
          {onOpenView ? (
            <DropdownMenuItem onSelect={() => onOpenView("work")}>
              <FileText className="h-4 w-4" /> Open in My Work
            </DropdownMenuItem>
          ) : null}
          {onOpenView ? (
            <DropdownMenuItem onSelect={() => onOpenView("library")}>
              <FileText className="h-4 w-4" /> Open My Library
            </DropdownMenuItem>
          ) : null}
        </DropdownMenuContent>
      </DropdownMenu>
    </div>
  );
}

export function StudyMessageItem({
  message,
  onOpenView,
}: {
  message: StudyMessage;
  onOpenView?: ((view: StudyView) => void) | undefined;
}) {
  if (message.role === "user") {
    const time = message.timeLabel ?? formatClock(message.created_at);
    return (
      <div className="flex items-start justify-end gap-2.5">
        <div className="max-w-[88%] sm:max-w-[76%]">
          <div className="whitespace-pre-wrap rounded-2xl rounded-se-md border border-primary/10 bg-gradient-to-br from-primary/[0.09] to-primary/[0.05] px-4 py-3 text-[15px] leading-7 text-foreground">
            {message.content}
          </div>
          {time ? (
            <p className="mt-1.5 flex items-center justify-end gap-1 pe-1 text-[11px] text-muted-foreground">
              {time}
              <CheckCheck className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
            </p>
          ) : null}
        </div>
        <span className="grid h-9 w-9 shrink-0 place-items-center rounded-full border bg-card text-primary shadow-soft">
          <UserRound className="h-4 w-4" />
        </span>
      </div>
    );
  }

  const steps = message.steps ?? [];
  const hasSteps = steps.length > 0;
  const toolRunning = message.tool?.status === "running" || message.tool?.status === "queued";
  const toolError = message.tool?.status === "error";
  const isStreamingPlaceholder = toolRunning && !message.content && !message.artifact;
  const showDiagram =
    hasSteps &&
    /backprop|backward pass|forward pass|neural net|انتشار عكسي|الشبكة العصبية/i.test(
      `${message.content} ${steps.map((step) => step.title).join(" ")}`,
    );
  const hasBody = Boolean(message.content) || hasSteps || Boolean(message.equation);
  const hasFooter =
    Boolean(message.citations?.length) ||
    hasBody ||
    Boolean(message.takeaway) ||
    Boolean(message.artifact);

  return (
    <div className="flex items-start gap-2.5 sm:gap-3">
      <span className="hidden h-9 w-9 shrink-0 place-items-center rounded-full bg-gradient-to-br from-primary to-[#7c5cff] text-white shadow-glow sm:grid">
        <Sparkles className="h-4 w-4" />
      </span>
      <div className="min-w-0 flex-1 rounded-3xl border border-border/70 bg-card p-4 shadow-soft sm:p-5">
        {message.sample || toolError ? (
          <div className="mb-3 flex flex-wrap items-center gap-2">
            {message.sample ? (
              <StudyBadge tone="warning" className="px-2 py-0.5">
                <Sparkles className="h-3 w-3" /> Sample preview
              </StudyBadge>
            ) : null}
            {toolError ? (
              <StudyBadge tone="danger" className="px-2 py-0.5">
                <AlertTriangle className="h-3 w-3" /> {message.tool?.label ?? "Agent notice"}
              </StudyBadge>
            ) : null}
          </div>
        ) : null}

        {isStreamingPlaceholder ? (
          <div className="flex items-center gap-3 py-1 text-sm text-muted-foreground">
            <Loader2 className="h-4 w-4 animate-spin text-primary" />
            <span>{message.tool?.label ?? "Thinking…"}</span>
            <TypingDots />
          </div>
        ) : (
          <>
            {message.content ? <StudyMarkdown text={message.content} /> : null}

            {hasSteps ? (
              <div className="mt-5 border-t border-border/60 pt-4">
                <h3 className="mb-4 font-display text-[17px] font-bold text-foreground">
                  How it Works (Step by Step)
                </h3>
                <div
                  className={cn(
                    showDiagram &&
                      "grid gap-5 lg:grid-cols-[minmax(0,1.08fr)_minmax(0,0.92fr)] lg:items-start",
                  )}
                >
                  <div className="min-w-0">
                    <ol className="relative space-y-4">
                      {steps.map((step, index) => (
                        <li
                          key={`${message.id}-step-${step.index}`}
                          className="relative flex gap-3"
                        >
                          {index < steps.length - 1 ? (
                            <span
                              aria-hidden="true"
                              className="absolute start-[13px] top-7 h-[calc(100%-0.25rem)] w-px bg-border"
                            />
                          ) : null}
                          <span className="relative z-10 grid h-7 w-7 shrink-0 place-items-center rounded-full border border-primary/15 bg-primary/[0.07] text-xs font-bold text-primary">
                            {step.index}
                          </span>
                          <div className="min-w-0 pt-0.5">
                            <p className="text-sm font-semibold leading-5 text-foreground">
                              {step.title}
                            </p>
                            <p className="mt-1 text-[13.5px] leading-6 text-muted-foreground">
                              {step.body}
                            </p>
                          </div>
                        </li>
                      ))}
                    </ol>
                    {message.equation ? <EquationDisplay equation={message.equation} /> : null}
                  </div>
                  {showDiagram ? <BackpropDiagram /> : null}
                </div>
              </div>
            ) : message.equation ? (
              <EquationDisplay equation={message.equation} />
            ) : null}

            {message.takeaway ? (
              <div className="mt-5 flex items-start gap-3 rounded-2xl border border-primary/10 bg-info-soft/70 px-4 py-3.5">
                <span className="mt-0.5 grid h-7 w-7 shrink-0 place-items-center rounded-xl bg-card text-primary shadow-soft">
                  <Lightbulb className="h-4 w-4" />
                </span>
                <div className="min-w-0">
                  <p className="font-display text-sm font-bold text-foreground">Key Takeaway</p>
                  <p className="mt-1 text-[13.5px] leading-6 text-foreground/80">
                    {message.takeaway}
                  </p>
                </div>
              </div>
            ) : null}

            {message.artifact ? (
              <div className="mt-4">
                <StudyArtifactCard artifact={message.artifact} onOpenView={onOpenView} />
              </div>
            ) : null}
          </>
        )}

        {hasFooter ? (
          <div className="mt-4 flex flex-wrap items-center justify-between gap-2">
            {message.citations?.length ? (
              <StudyCitations citations={message.citations} />
            ) : (
              <span />
            )}
            {!isStreamingPlaceholder ? (
              <MessageActions message={message} onOpenView={onOpenView} />
            ) : null}
          </div>
        ) : null}
      </div>
    </div>
  );
}
