import { useEffect, useRef } from "react";
import { Sparkles, X } from "lucide-react";
import { SAMPLE_SUGGESTIONS, formatBytes } from "@/lib/study-agent/sample";
import { pendingToolLabel, type StudyWorkspaceMode } from "@/lib/study-agent/store";
import type { StudyAgentChoice, StudyFile, StudyMessage, StudyView } from "@/lib/study-agent/types";
import { cn } from "@/lib/utils";
import { FileTypeBadge, StudyBadge } from "./shared";
import { StudyMessageItem } from "./StudyMessageItem";

const LIVE_SUGGESTIONS = [
  "Explain the main concept in my selected file in simple steps.",
  "Summarize my selected document for revision.",
  "Quiz me on this topic, one question at a time.",
  "Create an exam from these materials with a mix of question types.",
];

function fileChipMeta(file: StudyFile): string {
  if (file.page_count) {
    return `${file.page_count} ${file.type.toLowerCase() === "pptx" ? "slides" : "pages"}`;
  }
  return formatBytes(file.size_bytes);
}

export function StudyChat({
  messages,
  selectedFiles,
  sending,
  mode,
  activeAgent,
  onRemoveFile,
  onSuggestion,
  onOpenView,
}: {
  messages: StudyMessage[];
  selectedFiles: StudyFile[];
  sending: boolean;
  mode: StudyWorkspaceMode;
  activeAgent: StudyAgentChoice;
  onRemoveFile: (fileId: string) => void;
  onSuggestion: (text: string) => void;
  onOpenView: (view: StudyView) => void;
}) {
  const bottomRef = useRef<HTMLDivElement>(null);
  const scrollRef = useRef<HTMLDivElement>(null);
  const nearBottomRef = useRef(true);
  const lastMessageIdRef = useRef<string | undefined>(undefined);
  const last = messages.at(-1);
  const waitingForFirstReply = sending && last?.role === "user";
  const suggestions = mode === "preview" ? SAMPLE_SUGGESTIONS : LIVE_SUGGESTIONS;

  // Auto-scroll only for a genuinely new message (or while the student is
  // already at the bottom). Polling updates — e.g. video render progress —
  // replace the messages array every few seconds and must never yank the
  // scroll position while the student is reading above.
  useEffect(() => {
    const lastId = messages.at(-1)?.id;
    const isNewMessage = lastId !== lastMessageIdRef.current;
    lastMessageIdRef.current = lastId;
    if (!isNewMessage && !nearBottomRef.current) return;
    if (!isNewMessage && !sending) return;
    const target = bottomRef.current;
    if (!target || typeof target.scrollIntoView !== "function") return;
    const reduce =
      typeof window !== "undefined" &&
      typeof window.matchMedia === "function" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    target.scrollIntoView({ block: "end", behavior: reduce ? "auto" : "smooth" });
  }, [messages, sending]);

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      {selectedFiles.length ? (
        <div
          aria-label="Files in Study context"
          className="flex shrink-0 flex-wrap items-center gap-2 px-4 pt-4 sm:px-6"
        >
          {selectedFiles.map((file) => {
            const pending =
              file.status === "UPLOADING" ||
              file.status === "QUEUED" ||
              file.status === "PROCESSING";
            return (
              <div
                key={file.id}
                className="inline-flex max-w-full items-center gap-2 rounded-xl border border-border/70 bg-card py-1.5 pe-1.5 ps-1.5 shadow-soft"
              >
                <FileTypeBadge type={file.type} className="h-8 w-8 rounded-lg text-[9px]" />
                <span className="truncate text-xs font-semibold sm:text-[13px]">{file.name}</span>
                <span className="hidden shrink-0 text-[11px] text-muted-foreground sm:inline">
                  · {fileChipMeta(file)}
                </span>
                {pending ? (
                  <span className="shrink-0 text-[11px] text-primary">Processing</span>
                ) : file.status === "FAILED" ? (
                  <span className="shrink-0 text-[11px] text-destructive">Failed</span>
                ) : file.status === "PARTIALLY_PROCESSED" ? (
                  <span className="hidden shrink-0 text-[11px] text-warning sm:inline">
                    Keyword search only
                  </span>
                ) : null}
                <button
                  type="button"
                  aria-label={`Remove ${file.name} from Study context`}
                  onClick={() => onRemoveFile(file.id)}
                  className="grid h-6 w-6 shrink-0 place-items-center rounded-lg text-muted-foreground transition hover:bg-muted hover:text-destructive"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </div>
            );
          })}
        </div>
      ) : null}

      <div
        ref={scrollRef}
        onScroll={(event) => {
          const el = event.currentTarget;
          nearBottomRef.current =
            el.scrollHeight - el.scrollTop - el.clientHeight < 160;
        }}
        className="chat-scroll min-h-0 flex-1 overflow-y-auto px-4 py-5 sm:px-6"
      >
        <div className="mx-auto w-full max-w-3xl space-y-6">
          {messages.length === 0 ? (
            <div className="flex min-h-[340px] flex-col items-center justify-center py-8 text-center">
              <span className="grid h-14 w-14 place-items-center rounded-2xl bg-brand text-navy shadow-glow">
                <Sparkles className="h-6 w-6" />
              </span>
              <h2 className="mt-4 font-display text-xl font-bold">
                {mode === "preview" ? "Sample preview chat" : "How can I help you study?"}
              </h2>
              <p className="mt-2 max-w-md text-sm leading-6 text-muted-foreground">
                {mode === "preview"
                  ? "This preview shows the Study Assistant layout with fixed sample data. Nothing here is generated from your own files until the live backend is connected."
                  : "Pick one or more study files in Study context, then ask for an explanation, a summary, a quiz, an exam, a lesson plan or verified related courses."}
              </p>
              <div className="mt-5 flex max-w-2xl flex-wrap justify-center gap-2">
                {suggestions.map((suggestion) => (
                  <button
                    key={suggestion}
                    type="button"
                    onClick={() => onSuggestion(suggestion)}
                    className="rounded-xl border border-border/70 bg-card px-3.5 py-2 text-xs font-medium leading-5 text-foreground/80 shadow-soft transition hover:border-primary/40 hover:bg-primary/5 hover:text-primary"
                  >
                    {suggestion}
                  </button>
                ))}
              </div>
              {mode === "preview" ? (
                <StudyBadge tone="warning" className="mt-4">
                  Sample prompts · fixed preview answers
                </StudyBadge>
              ) : null}
            </div>
          ) : (
            messages.map((message) => (
              <div key={message.id} className="animate-fade-up">
                <StudyMessageItem message={message} onOpenView={onOpenView} />
              </div>
            ))
          )}

          {waitingForFirstReply ? (
            <div className="flex items-start gap-2.5 sm:gap-3">
              <span className="hidden h-9 w-9 shrink-0 place-items-center rounded-xl bg-brand text-navy shadow-soft sm:grid">
                <Sparkles className="h-4 w-4" />
              </span>
              <div
                role="status"
                className={cn(
                  "inline-flex items-center gap-2.5 rounded-2xl border border-border/70 bg-card px-4 py-3 text-sm text-muted-foreground shadow-soft",
                )}
              >
                <span className="inline-flex items-center gap-1" aria-hidden="true">
                  {[0, 1, 2].map((index) => (
                    <span
                      key={index}
                      className="h-1.5 w-1.5 animate-bounce rounded-full bg-primary/60"
                      style={{ animationDelay: `${index * 120}ms` }}
                    />
                  ))}
                </span>
                {mode === "preview"
                  ? "Showing a sample preview reply."
                  : pendingToolLabel(activeAgent)}
              </div>
            </div>
          ) : null}

          <div ref={bottomRef} />
        </div>
      </div>
    </div>
  );
}
