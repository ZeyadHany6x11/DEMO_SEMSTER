import {
  Fragment,
  useCallback,
  useEffect,
  useRef,
  useState,
  type FormEvent,
  type ReactNode,
} from "react";
import {
  ArrowUp,
  Bot,
  BookOpen,
  FileText,
  LoaderCircle,
  MessageSquarePlus,
  Sparkles,
  Trash2,
} from "lucide-react";
import type { AcademicSource } from "@/lib/academic-chat/corpus";
import type { AnswerMeta, AnswerSource } from "@/lib/answer-meta";
import { normaliseMeta } from "@/lib/answer-meta";
import { RouteBadge } from "@/components/semster/RouteBadge";
import { SourceList as CitationSourceList } from "@/components/semster/SourceCard";
import { Textarea } from "@/components/ui/textarea";
import { Button } from "@/components/ui/button";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";
import { getSession, usePrefs, useSession } from "@/lib/semster-store";
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";

const prompts = [
  "What courses are in the first semester of Data Science?",
  "Summarize the Machine Intelligence study plan for level 2.",
  "What is the description and credit load for CS111?",
];
type ResponseMode = "fast" | "balanced" | "deep";
const RESPONSE_MODE_OPTIONS: Array<{
  value: ResponseMode;
  label: string;
  labelAr: string;
  description: string;
  descriptionAr: string;
  useWhen: string;
  useWhenAr: string;
}> = [
  {
    value: "fast",
    label: "Fast",
    labelAr: "سريع",
    description: "Quick, concise answers for simple questions and fast lookups.",
    descriptionAr: "إجابات سريعة ومختصرة للأسئلة البسيطة والبحث السريع.",
    useWhen: "Use for simple questions and quick facts.",
    useWhenAr: "استخدمه للأسئلة البسيطة والحقائق السريعة.",
  },
  {
    value: "balanced",
    label: "Balanced",
    labelAr: "متوازن",
    description: "A useful balance of speed and explanation for everyday academic questions.",
    descriptionAr: "توازن مناسب بين السرعة والشرح للأسئلة الأكاديمية اليومية.",
    useWhen: "Use for everyday academic questions.",
    useWhenAr: "استخدمه للأسئلة الأكاديمية اليومية.",
  },
  {
    value: "deep",
    label: "Deep",
    labelAr: "متعمق",
    description: "More detailed explanations for complex questions that need careful reasoning.",
    descriptionAr: "شرح أكثر تفصيلًا للأسئلة المعقدة التي تحتاج إلى تحليل متأنٍ.",
    useWhen: "Use for complex questions that need careful reasoning.",
    useWhenAr: "استخدمه للأسئلة المعقدة التي تحتاج إلى تحليل متأنٍ.",
  },
];

function normaliseResponseMode(value: unknown): ResponseMode {
  return value === "fast" || value === "deep" || value === "balanced" ? value : "balanced";
}

type ConversationTurn = {
  id: string;
  question: string;
  answer: string;
  sources: AcademicSource[];
  meta?: AnswerMeta;
};
type ConversationSession = {
  id: string;
  title: string;
  updatedAt: number;
  turns: ConversationTurn[];
  responseMode?: ResponseMode;
};
type RemoteSession = { session_id: string; title: string; updated_at: string };
const API_BASE = (import.meta.env["VITE_RAG_API_URL"] ?? "").replace(/\/$/u, "");

function newSessionId() {
  return (
    globalThis.crypto?.randomUUID?.() ??
    `session_${Date.now()}_${Math.random().toString(36).slice(2)}`
  );
}

function isSource(value: unknown): value is AcademicSource {
  if (!value || typeof value !== "object") return false;
  const source = value as Record<string, unknown>;
  return (
    ["id", "title", "type", "program", "location", "reference", "snippet"].every(
      (key) => typeof source[key] === "string",
    ) &&
    (source["content"] === undefined || typeof source["content"] === "string")
  );
}

function isTurn(value: unknown): value is ConversationTurn {
  if (!value || typeof value !== "object") return false;
  const turn = value as Record<string, unknown>;
  return (
    typeof turn["id"] === "string" &&
    typeof turn["question"] === "string" &&
    typeof turn["answer"] === "string" &&
    Array.isArray(turn["sources"]) &&
    turn["sources"].every(isSource) &&
    (turn["meta"] === undefined || (typeof turn["meta"] === "object" && turn["meta"] !== null))
  );
}

function answerSourceFromLegacy(source: AcademicSource): AnswerSource {
  const type = source.type.toLowerCase();
  const kind: AnswerSource["kind"] = type.includes("student")
    ? "student_record"
    : type.includes("study plan")
      ? "study_plan"
      : type.includes("requirement") || type.includes("rule")
        ? "requirement"
        : type.includes("course")
          ? "course"
          : "programme_note";
  return {
    id: source.id,
    kind,
    title: source.title,
    ...(source.program ? { programme: source.program } : {}),
    ...(source.snippet ? { snippet: source.snippet } : {}),
    ...([source.reference, source.location].filter(Boolean).join(" · ")
      ? { reference: [source.reference, source.location].filter(Boolean).join(" · ") }
      : {}),
  };
}

function metadataForTurn(turn: ConversationTurn): AnswerMeta {
  if (turn.meta) return normaliseMeta(turn.meta);
  const sources = turn.sources.map(answerSourceFromLegacy);
  const hasRecord = sources.some((source) => source.kind === "student_record");
  const hasDocuments = sources.some((source) => source.kind !== "student_record");
  return normaliseMeta({
    route: sources.length ? "unknown" : "none",
    basis:
      hasRecord && hasDocuments
        ? "both"
        : hasRecord
          ? "record"
          : hasDocuments
            ? "documents"
            : "none",
    sources,
  });
}

function isSession(value: unknown): value is ConversationSession {
  if (!value || typeof value !== "object") return false;
  const session = value as Record<string, unknown>;
  return (
    typeof session["id"] === "string" &&
    typeof session["title"] === "string" &&
    typeof session["updatedAt"] === "number" &&
    Array.isArray(session["turns"]) &&
    session["turns"].every(isTurn)
  );
}

function textDirection(text: string): "rtl" | "ltr" {
  return /[\u0600-\u08ff]/u.test(text) ? "rtl" : "ltr";
}

function inlineMarkdown(text: string): ReactNode[] {
  return text.split(/(\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*)/gu).map((part, index) => {
    if (part.startsWith("**") && part.endsWith("**")) {
      return (
        <strong key={index} className="font-semibold text-foreground">
          {part.slice(2, -2)}
        </strong>
      );
    }
    if (part.startsWith("`") && part.endsWith("`")) {
      return (
        <code
          key={index}
          dir="ltr"
          className="rounded-md bg-muted px-1.5 py-0.5 font-mono text-[0.9em] text-primary"
        >
          {part.slice(1, -1)}
        </code>
      );
    }
    if (part.startsWith("*") && part.endsWith("*")) {
      return <em key={index}>{part.slice(1, -1)}</em>;
    }
    return <Fragment key={index}>{part}</Fragment>;
  });
}

function markdownCells(line: string): string[] {
  return line
    .trim()
    .replace(/^\|/u, "")
    .replace(/\|$/u, "")
    .split("|")
    .map((cell) => cell.trim());
}

function AnswerContent({
  text,
  typing = false,
  onTypingComplete,
}: {
  text: string;
  typing?: boolean;
  onTypingComplete?: () => void;
}) {
  const [visibleText, setVisibleText] = useState(typing ? "" : text);
  const completionRef = useRef(onTypingComplete);
  useEffect(() => {
    completionRef.current = onTypingComplete;
  }, [onTypingComplete]);

  useEffect(() => {
    if (!typing) {
      setVisibleText(text);
      return;
    }

    const graphemes = text.match(/\P{M}\p{M}*|\p{M}+/gu) ?? Array.from(text);
    if (!graphemes.length) {
      setVisibleText(text);
      completionRef.current?.();
      return;
    }

    setVisibleText("");
    let position = 0;
    const chunkSize = Math.max(1, Math.ceil(graphemes.length / 48));
    const timer = window.setInterval(() => {
      position = Math.min(graphemes.length, position + chunkSize);
      setVisibleText(graphemes.slice(0, position).join(""));
      if (position >= graphemes.length) {
        window.clearInterval(timer);
        completionRef.current?.();
      }
    }, 24);

    return () => window.clearInterval(timer);
  }, [text, typing]);

  const lines = visibleText.replace(/\r\n/gu, "\n").split("\n");
  const blocks: ReactNode[] = [];
  const headingPattern = /^\s{0,3}(#{1,3})\s+(.+)$/u;
  const bulletPattern = /^\s*[-*]\s+(.+)$/u;
  const orderedPattern = /^\s*\d+[.)]\s+(.+)$/u;
  const tableSeparatorPattern = /^\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)+\|?\s*$/u;
  const beginsTable = (index: number) =>
    index + 1 < lines.length &&
    lines[index]!.includes("|") &&
    tableSeparatorPattern.test(lines[index + 1]!);

  for (let index = 0; index < lines.length;) {
    const line = lines[index]!.trim();
    if (!line) {
      index += 1;
      continue;
    }

    const heading = line.match(headingPattern);
    if (heading) {
      const HeadingTag = heading[1]!.length === 1 ? "h3" : "h4";
      blocks.push(
        <HeadingTag
          key={`heading-${index}`}
          className="mb-2 mt-5 first:mt-0 font-display text-base font-bold text-primary"
        >
          {inlineMarkdown(heading[2]!)}
        </HeadingTag>,
      );
      index += 1;
      continue;
    }

    if (beginsTable(index)) {
      const headers = markdownCells(line);
      index += 2;
      const rows: string[][] = [];
      while (index < lines.length && lines[index]!.includes("|")) {
        rows.push(markdownCells(lines[index]!));
        index += 1;
      }
      blocks.push(
        <div
          key={`table-${index}`}
          className="my-4 overflow-x-auto rounded-xl border bg-background"
        >
          <table className="w-full min-w-max border-collapse text-start text-xs sm:text-sm">
            <thead className="bg-muted/70">
              <tr>
                {headers.map((cell, cellIndex) => (
                  <th
                    key={cellIndex}
                    scope="col"
                    className="border-b px-3 py-2.5 text-start font-semibold"
                  >
                    {inlineMarkdown(cell)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row, rowIndex) => (
                <tr
                  key={rowIndex}
                  className="border-b last:border-0 odd:bg-background even:bg-muted/20"
                >
                  {headers.map((_, cellIndex) => (
                    <td key={cellIndex} className="px-3 py-2.5 align-top leading-6">
                      {inlineMarkdown(row[cellIndex] ?? "")}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>,
      );
      continue;
    }

    if (bulletPattern.test(line)) {
      const items: string[] = [];
      while (index < lines.length) {
        const item = lines[index]!.trim().match(bulletPattern);
        if (!item) break;
        items.push(item[1]!);
        index += 1;
      }
      blocks.push(
        <ul key={`list-${index}`} className="my-3 list-disc space-y-1.5 ps-6 marker:text-primary">
          {items.map((item, itemIndex) => (
            <li key={itemIndex} className="ps-1 leading-7">
              {inlineMarkdown(item)}
            </li>
          ))}
        </ul>,
      );
      continue;
    }

    if (orderedPattern.test(line)) {
      const items: string[] = [];
      while (index < lines.length) {
        const item = lines[index]!.trim().match(orderedPattern);
        if (!item) break;
        items.push(item[1]!);
        index += 1;
      }
      blocks.push(
        <ol
          key={`ordered-${index}`}
          className="my-3 list-decimal space-y-1.5 ps-6 marker:font-semibold marker:text-primary"
        >
          {items.map((item, itemIndex) => (
            <li key={itemIndex} className="ps-1 leading-7">
              {inlineMarkdown(item)}
            </li>
          ))}
        </ol>,
      );
      continue;
    }

    const paragraph = [line];
    index += 1;
    while (
      index < lines.length &&
      lines[index]!.trim() &&
      !headingPattern.test(lines[index]!.trim()) &&
      !bulletPattern.test(lines[index]!.trim()) &&
      !orderedPattern.test(lines[index]!.trim()) &&
      !beginsTable(index)
    ) {
      paragraph.push(lines[index]!.trim());
      index += 1;
    }
    blocks.push(
      <p key={`paragraph-${index}`} className="my-2 leading-7">
        {paragraph.map((part, partIndex) => (
          <Fragment key={partIndex}>
            {partIndex > 0 && <br />}
            {inlineMarkdown(part)}
          </Fragment>
        ))}
      </p>,
    );
  }

  return (
    <div className="space-y-1">
      {blocks}
      {typing && visibleText.length < text.length && (
        <span
          aria-hidden="true"
          className="ms-1 inline-block h-4 w-0.5 translate-y-0.5 animate-pulse rounded-full bg-primary"
        />
      )}
    </div>
  );
}

async function apiRequest<T>(path: string, init?: RequestInit): Promise<T> {
  const session = getSession();
  const authHeaders: Record<string, string> = {};
  if (session?.guestId) authHeaders["X-Guest-ID"] = session.guestId;
  let response: Response;
  try {
    response = await fetch(`${API_BASE}/api${path}`, {
      ...init,
      credentials: "include",
      headers: { "Content-Type": "application/json", ...authHeaders, ...init?.headers },
    });
  } catch {
    throw new Error("Could not reach SEMSTER AI. Start the Python service and try again.");
  }
  const payload: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const detail =
      payload && typeof payload === "object" && "detail" in payload
        ? (payload as { detail?: unknown }).detail
        : null;
    throw new Error(
      typeof detail === "string" ? detail : `SEMSTER AI returned ${response.status}.`,
    );
  }
  return payload as T;
}

function SourceCard({
  source,
  index,
  onOpen,
}: {
  source: AcademicSource;
  index: number;
  onOpen: (source: AcademicSource) => void;
}) {
  const details = [source.program, source.location].filter(Boolean).join(" · ");
  return (
    <button
      type="button"
      onClick={() => onOpen(source)}
      aria-label={`Open full source: ${source.title}`}
      className="w-full rounded-xl border bg-card p-4 text-start shadow-sm transition hover:border-primary/50 hover:shadow-soft focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
    >
      <div className="flex items-start gap-3">
        <span className="grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-info-soft text-info">
          <FileText className="h-4 w-4" />
        </span>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <span className="text-[10px] font-bold uppercase tracking-wider text-primary">
              Source {index + 1}
            </span>
            {source.type && (
              <span className="rounded-full bg-muted px-2 py-0.5 text-[10px] font-medium text-muted-foreground">
                {source.type}
              </span>
            )}
          </div>
          <h3 className="mt-1 text-sm font-semibold leading-snug">{source.title}</h3>
          {details && <p className="mt-1 text-xs text-muted-foreground">{details}</p>}
        </div>
      </div>
      {source.snippet && (
        <p className="mt-3 line-clamp-5 whitespace-pre-wrap rounded-lg bg-muted/50 p-3 text-xs leading-relaxed text-foreground/80">
          {source.snippet}
        </p>
      )}
      {source.reference && (
        <p className="mt-2 break-words text-[10px] text-muted-foreground">
          File: {source.reference}
        </p>
      )}
    </button>
  );
}

export function AcademicChatView({
  initialQ,
  courseCode,
  newConversationKey,
}: {
  initialQ?: string;
  courseCode?: string;
  newConversationKey?: string;
}) {
  const currentSession = useSession();
  const arabic = usePrefs().lang === "ar";
  const historyKey = `semster-ai-history-v3:${currentSession?.guest ? currentSession.guestId : (currentSession?.id ?? "local")}`;
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [typingTurnId, setTypingTurnId] = useState<string | null>(null);
  const [activityIndex, setActivityIndex] = useState(0);
  const [sessions, setSessions] = useState<ConversationSession[]>([]);
  const [activeSessionId, setActiveSessionId] = useState("");
  const [historyReady, setHistoryReady] = useState(false);
  const [loadedHistoryKey, setLoadedHistoryKey] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [selectedSource, setSelectedSource] = useState<AcademicSource | null>(null);
  const [sessionToDelete, setSessionToDelete] = useState<ConversationSession | null>(null);
  const [deletingSession, setDeletingSession] = useState(false);
  const endRef = useRef<HTMLDivElement>(null);
  const activeSession = sessions.find((session) => session.id === activeSessionId);
  const turns = activeSession?.turns ?? [];
  const responseMode = normaliseResponseMode(activeSession?.responseMode);

  useEffect(() => {
    if (!loading) {
      setActivityIndex(0);
      return;
    }
    const timer = window.setInterval(() => setActivityIndex((value) => (value + 1) % 3), 1700);
    return () => window.clearInterval(timer);
  }, [loading]);

  useEffect(() => {
    if (initialQ) setInput(initialQ);
    else if (courseCode)
      setInput(arabic ? `اشرح لي مقرر ${courseCode}` : `Describe course ${courseCode}`);
  }, [initialQ, courseCode, arabic]);

  useEffect(() => {
    setHistoryReady(false);
    setLoadedHistoryKey("");
    let cachedSessions: ConversationSession[] = [];
    let cachedActiveId = "";
    try {
      const stored = JSON.parse(localStorage.getItem(historyKey) ?? "null") as unknown;
      if (
        stored &&
        typeof stored === "object" &&
        "sessions" in stored &&
        Array.isArray((stored as { sessions?: unknown }).sessions)
      ) {
        const cache = stored as { sessions: unknown[]; activeSessionId?: unknown };
        cachedSessions = cache.sessions.filter(isSession);
        cachedActiveId = typeof cache.activeSessionId === "string" ? cache.activeSessionId : "";
      }
    } catch {
      localStorage.removeItem(historyKey);
    }

    if (!cachedSessions.length) {
      const id = cachedActiveId || newSessionId();
      cachedSessions = [
        {
          id,
          title: "New conversation",
          updatedAt: Date.now(),
          turns: [],
          responseMode: "balanced",
        },
      ];
      cachedActiveId = id;
    } else if (!cachedSessions.some((session) => session.id === cachedActiveId)) {
      cachedActiveId = cachedSessions[0]!.id;
    }
    setSessions(cachedSessions);
    setActiveSessionId(cachedActiveId);
    setLoadedHistoryKey(historyKey);
    setHistoryReady(true);

    void apiRequest<{ sessions: RemoteSession[] }>("/sessions")
      .then(({ sessions: remoteSessions }) => {
        const remoteIds = new Set(remoteSessions.map((session) => session.session_id));
        setSessions((current) => {
          const merged = new Map(current.map((session) => [session.id, session]));
          for (const remote of remoteSessions) {
            const cached = merged.get(remote.session_id);
            merged.set(remote.session_id, {
              id: remote.session_id,
              title: remote.title,
              updatedAt: Date.parse(remote.updated_at) || cached?.updatedAt || Date.now(),
              turns: cached?.turns ?? [],
              responseMode: cached?.responseMode ?? "balanced",
            });
          }
          return [...merged.values()].sort((left, right) => right.updatedAt - left.updatedAt);
        });
        if (remoteIds.has(cachedActiveId)) {
          void apiRequest<{ turns: ConversationTurn[] }>(
            `/sessions/${encodeURIComponent(cachedActiveId)}`,
          )
            .then(({ turns: remoteTurns }) => setSessionTurns(cachedActiveId, remoteTurns))
            .catch(() => undefined);
        }
      })
      .catch(() => undefined);
    // Conversation caches are separated by the active student's account.
  }, [historyKey]);

  useEffect(() => {
    if (historyReady && loadedHistoryKey === historyKey && sessions.length) {
      localStorage.setItem(historyKey, JSON.stringify({ activeSessionId, sessions }));
    }
  }, [activeSessionId, historyReady, historyKey, loadedHistoryKey, sessions]);

  useEffect(() => {
    if (turns.length) endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [turns.length]);

  const setSessionTurns = (sessionId: string, nextTurns: ConversationTurn[]) => {
    setSessions((current) =>
      current.map((session) =>
        session.id === sessionId ? { ...session, turns: nextTurns } : session,
      ),
    );
  };

  const setActiveResponseMode = (mode: ResponseMode) => {
    if (!activeSessionId) return;
    setSessions((current) =>
      current.map((session) =>
        session.id === activeSessionId ? { ...session, responseMode: mode } : session,
      ),
    );
  };

  const createSession = useCallback(() => {
    const id = newSessionId();
    setTypingTurnId(null);
    setSessions((current) => [
      { id, title: "New conversation", updatedAt: Date.now(), turns: [], responseMode: "balanced" },
      ...current,
    ]);
    setActiveSessionId(id);
    setInput("");
    setError(null);
  }, []);

  useEffect(() => {
    if (newConversationKey) createSession();
  }, [newConversationKey, createSession]);

  const deleteSession = async () => {
    if (!sessionToDelete || deletingSession) return;
    const session = sessionToDelete;
    setDeletingSession(true);
    setError(null);
    try {
      await apiRequest<{ deleted: boolean }>(`/sessions/${encodeURIComponent(session.id)}`, {
        method: "DELETE",
      });
      const remaining = sessions.filter((item) => item.id !== session.id);
      const replacement = remaining.length
        ? null
        : {
            id: newSessionId(),
            title: "New conversation",
            updatedAt: Date.now(),
            turns: [],
            responseMode: "balanced",
          };
      setSessions(replacement ? [replacement] : remaining);
      if (activeSessionId === session.id) {
        setTypingTurnId(null);
        setActiveSessionId(replacement?.id ?? remaining[0]!.id);
        setInput("");
      }
      setSessionToDelete(null);
    } catch (cause) {
      setSessionToDelete(null);
      setError(
        cause instanceof Error ? cause.message : "Could not delete this conversation. Try again.",
      );
    } finally {
      setDeletingSession(false);
    }
  };

  const openSession = async (sessionId: string) => {
    setTypingTurnId(null);
    setActiveSessionId(sessionId);
    setInput("");
    setError(null);
    try {
      const result = await apiRequest<{ turns: ConversationTurn[] }>(
        `/sessions/${encodeURIComponent(sessionId)}`,
      );
      setSessionTurns(sessionId, result.turns.filter(isTurn));
    } catch {
      // Local browser history remains available if this session only exists in the browser cache.
    }
  };

  const submitQuestion = async (value: string) => {
    const trimmed = value.trim();
    if (!trimmed || loading || !activeSessionId) return;
    const sessionId = activeSessionId;
    const selectedMode = responseMode;
    setLoading(true);
    setError(null);
    setInput("");
    try {
      const result = await apiRequest<{
        answer: string;
        session_id: string;
        sources: AcademicSource[];
        meta?: unknown;
      }>("/chat", {
        method: "POST",
        body: JSON.stringify({
          message: trimmed,
          session_id: sessionId,
          response_mode: selectedMode,
        }),
      });
      const sources = Array.isArray(result.sources) ? result.sources.filter(isSource) : [];
      const meta = result.meta
        ? normaliseMeta(result.meta)
        : metadataForTurn({
            id: "legacy",
            question: trimmed,
            answer: result.answer,
            sources,
          });
      const turn = {
        id: `${Date.now()}-${sessionId}`,
        question: trimmed,
        answer: result.answer,
        sources,
        meta,
      };
      setTypingTurnId(turn.id);
      setSessions((current) => {
        const found = current.some((session) => session.id === result.session_id);
        const title = trimmed.length > 80 ? `${trimmed.slice(0, 77).trimEnd()}…` : trimmed;
        if (!found)
          return [
            { id: result.session_id, title, updatedAt: Date.now(), turns: [turn] },
            ...current,
          ];
        return current.map((session) =>
          session.id === result.session_id
            ? {
                ...session,
                title: session.turns.length ? session.title : title,
                updatedAt: Date.now(),
                turns: [...session.turns, turn],
              }
            : session,
        );
      });
      setActiveSessionId(result.session_id);
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : "Could not reach SEMSTER AI. Start the Python service and try again.",
      );
      setInput(trimmed);
    } finally {
      setLoading(false);
    }
  };

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    void submitQuestion(input);
  };

  const openSource = (source: AcademicSource) => setSelectedSource(source);

  return (
    <div className="mx-auto w-full max-w-6xl space-y-7 px-4 py-8 sm:px-8 sm:py-10">
      <header className="relative overflow-hidden rounded-3xl bg-hero px-6 py-7 text-white shadow-soft sm:px-9 sm:py-9">
        <div className="absolute -end-8 -top-12 h-48 w-48 rounded-full bg-cyan/15 blur-3xl" />
        <div className="relative flex items-start gap-4">
          <div className="grid h-12 w-12 shrink-0 place-items-center rounded-2xl border border-white/15 bg-white/10">
            <Bot className="h-6 w-6 text-cyan" />
          </div>
          <div className="min-w-0">
            <div className="mb-2 inline-flex items-center gap-1.5 rounded-full border border-white/15 bg-white/10 px-2.5 py-1 text-[10px] font-semibold uppercase tracking-wider">
              <Sparkles className="h-3 w-3 text-cyan" />
              SEMSTER AI · Academic support
            </div>
            <h1 className="font-display text-2xl font-bold sm:text-3xl">SEMSTER AI</h1>
            <p className="mt-2 max-w-2xl text-sm leading-relaxed text-white/75">
              {arabic
                ? "اسأل عن سجلك الأكاديمي أو المقررات والخطط الدراسية. تستند الإجابات إلى بيانات الجامعة وتعرض مصادرها."
                : "Ask about your academic record, courses, and study plans. Answers use university records and show their sources."}
            </p>
            <div className="mt-5 flex flex-wrap gap-2 text-xs text-white/80">
              <span className="inline-flex items-center gap-1.5 rounded-full bg-white/10 px-3 py-1.5">
                <BookOpen className="h-3.5 w-3.5 text-cyan" />
                {arabic ? "سجلات أكاديمية موثقة" : "Verified academic records"}
              </span>
              <span className="inline-flex items-center gap-1.5 rounded-full bg-white/10 px-3 py-1.5">
                <FileText className="h-3.5 w-3.5 text-cyan" />
                {arabic ? "خطط دراسية" : "Study plans"}
              </span>
              <span className="rounded-full bg-white/10 px-3 py-1.5">
                {arabic ? "٣ برامج" : "3 programs"}
              </span>
            </div>
          </div>
        </div>
      </header>

      <div className="grid gap-5 lg:grid-cols-[15rem_minmax(0,1fr)]">
        <aside
          aria-label="Conversation history"
          className="h-fit rounded-2xl border bg-card p-3 shadow-soft"
        >
          <div className="flex items-center justify-between gap-2 px-1 pb-2">
            <div className="text-sm font-semibold">
              {arabic ? "محادثاتك" : "Your conversations"}
            </div>
            <button
              type="button"
              onClick={createSession}
              aria-label="Start a new conversation"
              title={arabic ? "بدء محادثة جديدة" : "Start a new conversation"}
              className="grid h-8 w-8 place-items-center rounded-lg text-primary transition hover:bg-accent"
            >
              <MessageSquarePlus className="h-4 w-4" />
            </button>
          </div>
          <div className="max-h-72 space-y-1 overflow-y-auto lg:max-h-[34rem]">
            {sessions.map((session) => (
              <div
                key={session.id}
                className={cn(
                  "group flex items-center gap-1 rounded-xl transition hover:bg-muted",
                  session.id === activeSessionId && "bg-accent text-foreground",
                )}
              >
                <button
                  type="button"
                  onClick={() => void openSession(session.id)}
                  aria-current={session.id === activeSessionId ? "page" : undefined}
                  className="min-w-0 flex-1 px-3 py-2.5 text-start"
                >
                  <span className="block truncate text-xs font-medium">{session.title}</span>
                  <span className="mt-1 block text-[10px] text-muted-foreground">
                    {session.turns.length}{" "}
                    {arabic ? "أسئلة" : session.turns.length === 1 ? "question" : "questions"}
                  </span>
                </button>
                <button
                  type="button"
                  onClick={() => setSessionToDelete(session)}
                  disabled={loading || deletingSession}
                  aria-label={`${arabic ? "حذف المحادثة" : "Delete conversation"}: ${session.title}`}
                  title={arabic ? "حذف المحادثة" : "Delete conversation"}
                  className="me-1 grid h-8 w-8 shrink-0 place-items-center rounded-lg text-muted-foreground opacity-70 transition hover:bg-destructive/10 hover:text-destructive focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:cursor-not-allowed disabled:opacity-40 sm:opacity-0 sm:group-hover:opacity-100 sm:group-focus-within:opacity-100"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            ))}
          </div>
          <button
            type="button"
            onClick={createSession}
            className="mt-2 flex w-full items-center justify-center gap-2 rounded-xl border border-dashed px-3 py-2.5 text-xs font-medium text-muted-foreground transition hover:border-primary/40 hover:text-foreground"
          >
            <MessageSquarePlus className="h-3.5 w-3.5" />
            {arabic ? "محادثة جديدة" : "New conversation"}
          </button>
        </aside>

        <section className="min-w-0 space-y-4" aria-label="SEMSTER AI">
          {!turns.length && !loading && !error && (
            <div className="rounded-2xl border bg-card p-5 sm:p-6">
              <div className="flex items-center gap-2 text-sm font-semibold">
                <Sparkles className="h-4 w-4 text-primary" />
                {arabic ? "جرّب سؤالًا" : "Try a question"}
              </div>
              <div className="mt-3 flex flex-wrap gap-2">
                {(arabic
                  ? [
                      "ما متطلبات مقرر الذكاء الاصطناعي؟",
                      "اعرض خطة المستوى الثاني لبرنامج علوم البيانات.",
                      "ما المقررات المتبقية لي؟",
                    ]
                  : prompts
                ).map((shownPrompt) => (
                  <button
                    key={shownPrompt}
                    type="button"
                    onClick={() => setInput(shownPrompt)}
                    className="rounded-full border bg-background px-3.5 py-2 text-start text-xs font-medium text-muted-foreground transition hover:border-primary/50 hover:bg-accent/50 hover:text-foreground"
                  >
                    {shownPrompt}
                  </button>
                ))}
              </div>
            </div>
          )}

          {loading && (
            <div
              className="rounded-2xl border bg-card p-5 shadow-soft"
              aria-live="polite"
              role="status"
            >
              <div className="flex items-center gap-2 text-xs font-semibold text-primary">
                <Bot className="h-4 w-4" /> SEMSTER AI
              </div>
              <p className="mt-3 flex items-center gap-2 text-sm text-muted-foreground transition-opacity">
                <LoaderCircle className="h-3.5 w-3.5 animate-spin text-primary/70" />
                {arabic
                  ? currentSession?.guest
                    ? [
                        "أبحث في المعلومات الجامعية…",
                        "أراجع بيانات المقررات والخطط الدراسية…",
                        "أجهّز إجابة واضحة…",
                      ][activityIndex]
                    : [
                        "أراجع سجلك الأكاديمي…",
                        "أبحث في بيانات المقررات والخطط الدراسية…",
                        "أجهّز إجابة واضحة…",
                      ][activityIndex]
                  : currentSession?.guest
                    ? [
                        "Searching university information…",
                        "Checking course and study-plan records…",
                        "Preparing a clear answer…",
                      ][activityIndex]
                    : [
                        "Checking your academic record…",
                        "Searching course and study-plan records…",
                        "Preparing a clear answer…",
                      ][activityIndex]}
              </p>
            </div>
          )}

          {error && (
            <div
              role="alert"
              className="rounded-2xl border border-destructive/30 bg-destructive/5 p-4 text-sm text-destructive"
            >
              {error}
            </div>
          )}

          {turns.map((turn) => {
            const meta = metadataForTurn(turn);
            const turnArabic = arabic || /[\u0600-\u06ff]/u.test(turn.question);
            return (
              <div key={turn.id} className="space-y-4 animate-fade-up">
                <article className="rounded-2xl border bg-card p-5 shadow-soft sm:p-6">
                  <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-primary">
                    <span className="grid h-7 w-7 place-items-center rounded-lg bg-info-soft">
                      <Bot className="h-4 w-4" />
                    </span>
                    SEMSTER AI
                  </div>
                  <RouteBadge
                    route={meta.route}
                    basis={meta.basis}
                    latencyMs={meta.latency_ms}
                    language={turnArabic ? "ar" : "en"}
                    className="mt-3"
                  />
                  <h2
                    dir={textDirection(turn.question)}
                    className="mt-4 text-start text-base font-semibold leading-7"
                  >
                    {turn.question}
                  </h2>
                  <div
                    dir={textDirection(turn.answer)}
                    className="mt-3 rounded-2xl bg-muted/30 px-4 py-3 text-start text-sm leading-7 text-foreground/90 sm:px-5 sm:py-4"
                  >
                    <AnswerContent
                      text={turn.answer}
                      typing={turn.id === typingTurnId}
                      onTypingComplete={() =>
                        setTypingTurnId((current) => (current === turn.id ? null : current))
                      }
                    />
                  </div>
                  {["structured", "hybrid", "agentic"].includes(meta.route) &&
                    !meta.sources.length &&
                    !meta.warnings.length && (
                    <p className="mt-4 rounded-xl bg-warning/10 p-3 text-xs text-muted-foreground">
                      {turnArabic
                        ? "لم تظهر مصادر جامعية داعمة لهذه الإجابة. جرّب صياغة السؤال بتفصيل أكبر."
                        : "No supporting university records were found. Try asking with more detail."}
                    </p>
                    )}
                </article>
                <CitationSourceList
                  sources={meta.sources}
                  warnings={meta.warnings}
                  onOpen={(source) => {
                    const original = turn.sources.find((item) => item.id === source.id);
                    if (original) openSource(original);
                  }}
                />
              </div>
            );
          })}

          <form
            onSubmit={handleSubmit}
            className="sticky bottom-0 z-10 -mx-2 rounded-2xl border bg-card/95 p-3 shadow-soft backdrop-blur transition focus-within:border-primary/50 sm:mx-0 sm:p-4"
          >
            <label htmlFor="academic-question" className="sr-only">
              {arabic ? "اسأل SEMSTER AI" : "Ask SEMSTER AI"}
            </label>
            <Textarea
              id="academic-question"
              value={input}
              onChange={(event) => setInput(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter" && !event.shiftKey) {
                  event.preventDefault();
                  void submitQuestion(input);
                }
              }}
              placeholder={
                arabic
                  ? "اسأل عن مقرر أو برنامج أو فصل دراسي أو خطتك…"
                  : "Ask about a course, program, semester, or study plan…"
              }
              rows={2}
              maxLength={1200}
              className="min-h-16 resize-y border-0 bg-transparent px-2 shadow-none focus-visible:ring-0"
            />
            <div className="mt-2 flex flex-wrap items-center justify-between gap-3 border-t pt-3">
              <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
                <span
                  id="response-mode-label"
                  className="text-[11px] font-medium text-muted-foreground"
                >
                  {arabic ? "نمط الرد" : "Response mode"}
                </span>
                <TooltipProvider delayDuration={250}>
                  <div
                    role="group"
                    aria-labelledby="response-mode-label"
                    className="inline-flex rounded-lg bg-muted/70 p-1"
                  >
                    {RESPONSE_MODE_OPTIONS.map((option) => {
                      const selected = responseMode === option.value;
                      return (
                        <Tooltip key={option.value}>
                          <TooltipTrigger asChild>
                            <button
                              type="button"
                              aria-pressed={selected}
                              onClick={() => setActiveResponseMode(option.value)}
                              className={cn(
                                "min-h-8 rounded-md px-2.5 text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-1",
                                selected
                                  ? "bg-background text-primary shadow-sm"
                                  : "text-muted-foreground hover:bg-background/70 hover:text-foreground",
                              )}
                            >
                              {arabic ? option.labelAr : option.label}
                            </button>
                          </TooltipTrigger>
                          <TooltipContent
                            side="top"
                            align="center"
                            sideOffset={8}
                            collisionPadding={12}
                            dir={arabic ? "rtl" : "ltr"}
                            className="max-w-72 whitespace-normal rounded-xl border bg-popover p-3 text-popover-foreground shadow-lg"
                          >
                            <p className="text-xs font-semibold">
                              {arabic ? option.labelAr : option.label}
                            </p>
                            <p className="mt-1 text-xs leading-relaxed text-muted-foreground">
                              {arabic ? option.descriptionAr : option.description}
                            </p>
                            <p className="mt-2 text-[11px] leading-relaxed text-muted-foreground">
                              <span className="font-semibold text-foreground">
                                {arabic ? "متى تستخدمه: " : "Use when: "}
                              </span>
                              {arabic ? option.useWhenAr : option.useWhen}
                            </p>
                          </TooltipContent>
                        </Tooltip>
                      );
                    })}
                  </div>
                </TooltipProvider>
              </div>
              <Button
                type="submit"
                size="sm"
                disabled={!input.trim() || loading}
                className="gap-2 rounded-full"
              >
                {loading ? (
                  <LoaderCircle className="h-4 w-4 animate-spin" />
                ) : (
                  <ArrowUp className="h-4 w-4" />
                )}
                {loading
                  ? arabic
                    ? "جارٍ البحث…"
                    : "Searching records…"
                  : arabic
                    ? "اسأل سمستر"
                    : "Ask SEMSTER AI"}
              </Button>
            </div>
          </form>
          <div ref={endRef} />
        </section>
      </div>
      <AlertDialog
        open={!!sessionToDelete}
        onOpenChange={(open) => {
          if (!open && !deletingSession) setSessionToDelete(null);
        }}
      >
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>
              {arabic ? "حذف هذه المحادثة؟" : "Delete this conversation?"}
            </AlertDialogTitle>
            <AlertDialogDescription>
              {arabic
                ? `سيتم حذف «${sessionToDelete?.title}» وجميع رسائلها نهائيًا.`
                : `“${sessionToDelete?.title}” and all its saved messages will be permanently removed.`}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel disabled={deletingSession}>
              {arabic ? "إلغاء" : "Cancel"}
            </AlertDialogCancel>
            <Button
              type="button"
              variant="destructive"
              onClick={() => void deleteSession()}
              disabled={deletingSession}
            >
              {deletingSession
                ? arabic
                  ? "جارٍ الحذف…"
                  : "Deleting…"
                : arabic
                  ? "حذف المحادثة"
                  : "Delete conversation"}
            </Button>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
      <p className="text-center text-[11px] text-muted-foreground">
        {arabic
          ? "تستند الإجابات ومصادرها إلى السجلات الجامعية المتاحة. راجع كليتك للتأكد من القرارات الأكاديمية الرسمية."
          : "Answers and sources use the university records available. Confirm official academic decisions with your faculty."}
      </p>

      <Sheet
        open={!!selectedSource}
        onOpenChange={(open) => {
          if (!open) setSelectedSource(null);
        }}
      >
        <SheetContent className="flex h-full w-[min(92vw,42rem)] flex-col gap-5 overflow-hidden sm:max-w-2xl">
          {selectedSource && (
            <>
              <SheetHeader className="shrink-0 pe-8">
                {selectedSource.type && (
                  <span className="text-xs font-semibold uppercase tracking-wider text-primary">
                    {selectedSource.type}
                  </span>
                )}
                <SheetTitle className="text-start font-display text-xl">
                  {selectedSource.title}
                </SheetTitle>
                {[selectedSource.program, selectedSource.location].filter(Boolean).length > 0 && (
                  <SheetDescription className="text-start">
                    {[selectedSource.program, selectedSource.location].filter(Boolean).join(" · ")}
                  </SheetDescription>
                )}
              </SheetHeader>
              {selectedSource.reference && (
                <div className="shrink-0 rounded-xl border bg-muted/40 px-4 py-3">
                  <p className="text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
                    Source file
                  </p>
                  <p className="mt-1 break-words text-xs font-medium">{selectedSource.reference}</p>
                </div>
              )}
              <div
                aria-label="Full source passage"
                tabIndex={0}
                className="min-h-0 flex-1 overflow-y-auto overscroll-contain rounded-xl border bg-card p-4 text-sm leading-7 text-foreground/90 whitespace-pre-wrap"
              >
                {selectedSource.content ?? selectedSource.snippet}
              </div>
            </>
          )}
        </SheetContent>
      </Sheet>
    </div>
  );
}
