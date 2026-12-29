import { useState } from "react";
import { Link } from "@tanstack/react-router";
import {
  Database,
  KeyRound,
  Loader2,
  RefreshCw,
  RotateCcw,
  Server,
  ShieldCheck,
  Wifi,
  WifiOff,
} from "lucide-react";
import { toast } from "sonner";
import { reconnect, resetPreviewWorkspace, useStudyWorkspace } from "@/lib/study-agent/store";
import { StudyBadge } from "../shared";

function Row({
  label,
  value,
  tone,
}: {
  label: string;
  value: string;
  tone?: "success" | "warning" | "danger" | "muted" | "primary";
}) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border/60 py-2.5 last:border-b-0">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="min-w-0 text-end text-xs font-semibold text-foreground">
        {tone ? (
          <StudyBadge tone={tone}>{value}</StudyBadge>
        ) : (
          <span className="break-all">{value}</span>
        )}
      </dd>
    </div>
  );
}

export function StudySettingsView({
  onNavigate,
}: {
  onNavigate: (view: "agent" | "library") => void;
}) {
  const { mode, previewReason, health, backendReachable, files, artifacts, conversations } =
    useStudyWorkspace();
  const [busy, setBusy] = useState<"reconnect" | "reset" | null>(null);
  const [confirmReset, setConfirmReset] = useState(false);

  const doReconnect = async () => {
    if (busy) return;
    setBusy("reconnect");
    try {
      await reconnect();
      toast.success("Rechecked the Study Assistant workspace.");
    } finally {
      setBusy(null);
    }
  };

  const doReset = () => {
    if (!confirmReset) {
      setConfirmReset(true);
      return;
    }
    resetPreviewWorkspace();
    setConfirmReset(false);
    toast.success("Sample preview workspace reset.");
  };

  const isPreview = mode === "preview";

  return (
    <div className="grid gap-5 lg:grid-cols-2">
      <section className="rounded-2xl border border-border/70 bg-card p-5 shadow-soft">
        <div className="flex items-start gap-3">
          <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-accent text-accent-foreground">
            {isPreview ? <WifiOff className="h-5 w-5" /> : <Wifi className="h-5 w-5" />}
          </span>
          <div className="min-w-0">
            <h2 className="font-display text-lg font-bold">Workspace mode</h2>
            <p className="mt-0.5 text-xs leading-5 text-muted-foreground">
              The Study Assistant always tells you whether answers are live or sample preview data.
            </p>
          </div>
        </div>

        <dl className="mt-4">
          <Row
            label="Current mode"
            value={isPreview ? "Sample preview" : "Live backend"}
            tone={isPreview ? "warning" : "success"}
          />
          {isPreview ? (
            <Row
              label="Why preview is active"
              value={
                previewReason === "guest"
                  ? "Guest session (preview only)"
                  : "Backend not reachable or still checking"
              }
              tone={previewReason === "guest" ? "primary" : "warning"}
            />
          ) : (
            <Row
              label="Student session"
              value="Signed in — files and chats are scoped to your account"
              tone="success"
            />
          )}
          <Row
            label="Backend reachable"
            value={
              backendReachable === true ? "Yes" : backendReachable === false ? "No" : "Not checked"
            }
            tone={
              backendReachable === true
                ? "success"
                : backendReachable === false
                  ? "warning"
                  : "muted"
            }
          />
          <Row
            label="Files in this workspace"
            value={`${files.length} (${isPreview ? "sample" : "yours"})`}
          />
          <Row label="Artifacts" value={String(artifacts.length)} />
          <Row label="Conversations" value={String(conversations.length)} />
        </dl>

        {isPreview && previewReason === "guest" ? (
          <Link
            to="/"
            className="mt-4 inline-flex h-10 items-center gap-2 rounded-xl bg-brand px-4 text-sm font-semibold text-navy shadow-soft transition hover:brightness-110"
          >
            Sign in with Student ID
          </Link>
        ) : null}
        {isPreview && previewReason !== "guest" ? (
          <p className="mt-3 text-xs leading-5 text-muted-foreground">
            Start the Python backend (default http://127.0.0.1:8000) and retry the connection to use
            live uploads, Qwen answers and persistent artifacts.
          </p>
        ) : null}
      </section>

      <section className="rounded-2xl border border-border/70 bg-card p-5 shadow-soft">
        <div className="flex items-start gap-3">
          <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-accent text-accent-foreground">
            <Server className="h-5 w-5" />
          </span>
          <div className="min-w-0 flex-1">
            <h2 className="font-display text-lg font-bold">Backend health</h2>
            <p className="mt-0.5 text-xs leading-5 text-muted-foreground">
              Read-only status reported by `GET /api/study/health`. No keys are ever sent to the
              browser.
            </p>
          </div>
          <button
            type="button"
            onClick={() => void doReconnect()}
            disabled={busy !== null}
            className="inline-flex h-9 shrink-0 items-center gap-1.5 rounded-xl border px-3 text-xs font-semibold transition hover:bg-muted disabled:opacity-60"
          >
            {busy === "reconnect" ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <RefreshCw className="h-3.5 w-3.5" />
            )}
            {mode === "live" ? "Refresh" : "Retry connection"}
          </button>
        </div>

        {health ? (
          <dl className="mt-4">
            <Row label="Model" value={health.model} />
            <Row label="Provider base URL" value={health.base_url} />
            <Row
              label="Model key configured on backend"
              value={health.llm_configured ? "Yes (APINEX_API_KEY / OPENAI_API_KEY)" : "No"}
              tone={health.llm_configured ? "success" : "danger"}
            />
            <Row
              label="Model available"
              value={health.llm_available ? "Yes" : "No"}
              tone={health.llm_available ? "success" : "warning"}
            />
            <Row
              label="Semantic embeddings"
              value={
                health.embeddings_available
                  ? "Available — BGE-M3 semantic retrieval"
                  : "Unavailable — keyword retrieval fallback"
              }
              tone={health.embeddings_available ? "success" : "warning"}
            />
            <Row
              label="Educational web search"
              value={
                health.web_search_configured
                  ? health.web_search_provider === "keyless" || !health.web_search_provider
                    ? "Available — keyless DuckDuckGo, Wikipedia and OpenAlex"
                    : `Configured — ${health.web_search_provider}`
                  : "Not configured"
              }
              tone={health.web_search_configured ? "success" : "warning"}
            />
            <Row
              label="Supported upload formats"
              value={health.supported_extensions.join(", ") || "—"}
            />
            <Row
              label="Video rendering"
              value={
                health.video_render_available
                  ? "Available — renders narrated MP4 lessons in the background"
                  : `Unavailable — ${health.video_render_error ?? "renderer not installed"}`
              }
              tone={health.video_render_available ? "success" : "warning"}
            />
          </dl>
        ) : (
          <p className="mt-4 rounded-2xl border border-dashed bg-muted/30 px-4 py-5 text-xs leading-5 text-muted-foreground">
            {mode === "loading"
              ? "Checking the Study Assistant backend…"
              : "Backend health is unavailable because the Python Study Assistant service is not reachable. Sample preview stays fully labelled until it reconnects."}
          </p>
        )}
      </section>

      <section className="rounded-2xl border border-border/70 bg-card p-5 shadow-soft">
        <div className="flex items-start gap-3">
          <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-accent text-accent-foreground">
            <Database className="h-5 w-5" />
          </span>
          <div className="min-w-0">
            <h2 className="font-display text-lg font-bold">Data & storage</h2>
            <p className="mt-0.5 text-xs leading-5 text-muted-foreground">
              Where your study materials and work live.
            </p>
          </div>
        </div>
        <div className="mt-4 space-y-2 text-xs leading-6 text-muted-foreground">
          {isPreview ? (
            <>
              <p>
                <strong className="text-foreground">Preview data is browser-local.</strong> The
                sample files, chat and artifact previews are fixed examples stored in this browser's
                localStorage. They are not uploaded and not tied to a student record.
              </p>
              <div className="flex flex-wrap gap-2 pt-2">
                <button
                  type="button"
                  onClick={doReset}
                  className={
                    confirmReset
                      ? "inline-flex h-10 items-center gap-2 rounded-xl border border-destructive bg-destructive px-4 text-sm font-semibold text-white transition hover:bg-destructive/90"
                      : "inline-flex h-10 items-center gap-2 rounded-xl border px-4 text-sm font-semibold text-foreground transition hover:bg-muted"
                  }
                >
                  <RotateCcw className="h-4 w-4" />
                  {confirmReset ? "Confirm reset sample workspace" : "Reset sample workspace"}
                </button>
              </div>
              <p className="text-[11px]">
                Resetting restores the original sample files, progress, artifacts and
                backpropagation chat in this browser.
              </p>
            </>
          ) : (
            <>
              <p>
                <strong className="text-foreground">Scoped to your student account.</strong> Files,
                extracted chunks, conversations, artifacts and progress are stored by the Python
                backend in its local SQLite store and file directory. Other students cannot read or
                search them.
              </p>
              <p>
                Deleting a file removes its stored upload and extracted content. Deleting an
                artifact does not delete the conversation it came from.
              </p>
            </>
          )}
          <p className="flex items-start gap-2 rounded-xl bg-muted/50 px-3 py-2">
            <KeyRound className="mt-0.5 h-3.5 w-3.5 shrink-0 text-primary" />
            <span>
              <strong className="text-foreground">Keys stay on the server.</strong> The browser
              never receives provider API keys and this Settings page never displays secrets.
            </span>
          </p>
        </div>
      </section>

      <section className="rounded-2xl border border-border/70 bg-card p-5 shadow-soft">
        <div className="flex items-start gap-3">
          <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-accent text-accent-foreground">
            <ShieldCheck className="h-5 w-5" />
          </span>
          <div className="min-w-0">
            <h2 className="font-display text-lg font-bold">What each agent can do</h2>
            <p className="mt-0.5 text-xs leading-5 text-muted-foreground">
              Honest limits of the current Study Assistant configuration.
            </p>
          </div>
        </div>
        <ul className="mt-4 space-y-2.5 text-xs leading-6 text-muted-foreground">
          <li>
            <strong className="text-foreground">Tutor, Summarizer, Quiz, Exam:</strong> answers and
            artifacts are generated only from text extracted from your selected ready files. If
            there is not enough relevant text, the agent says so instead of inventing content.
          </li>
          <li>
            <strong className="text-foreground">Course finder:</strong> only lists real results from
            Tavily/Exa when a backend key is configured, or from keyless DuckDuckGo, Wikipedia and
            OpenAlex. It never makes up course links and reports an explicit error if every source
            fails.
          </li>
          <li>
            <strong className="text-foreground">Video lessons:</strong> plans a lesson script and
            scene breakdown, then a durable background job renders slide visuals, narration and an
            MP4. The lesson is marked completed only after a playable MP4 is stored; otherwise the
            actual rendering error is shown. If narration synthesis fails, the video is rendered
            with silent audio and that is stated on the card.
          </li>
          <li>
            <strong className="text-foreground">Quizzes and exams:</strong> objective questions are
            graded deterministically by the backend and saved to your account. Open exam answers
            are evaluated against the model answer and rubric by the configured Qwen model; if the
            model cannot evaluate them, objective marks are saved and pending questions are
            reported.
          </li>
        </ul>
        <div className="mt-4 flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => onNavigate("library")}
            className="inline-flex h-9 items-center rounded-xl border px-3.5 text-xs font-semibold transition hover:bg-muted"
          >
            Open My Library
          </button>
          <button
            type="button"
            onClick={() => onNavigate("agent")}
            className="inline-flex h-9 items-center rounded-xl border border-primary/30 px-3.5 text-xs font-semibold text-primary transition hover:bg-primary/5"
          >
            Open Study Chat
          </button>
        </div>
      </section>
    </div>
  );
}
