import { useEffect } from "react";
import { useNavigate } from "@tanstack/react-router";
import { AlertTriangle, ChevronDown, GraduationCap, Loader2, RefreshCw, X } from "lucide-react";
import { signOut, useSession } from "@/lib/semster-store";
import {
  dismissSendError,
  reconnect,
  retrySend,
  interruptSending,
  sendMessage,
  syncSession,
  toggleFileSelection,
  useStudyWorkspace,
} from "@/lib/study-agent/store";
import {
  STUDY_AGENTS,
  type StudyAgentChoice,
  type StudyArtifactFilter,
  type StudyView,
} from "@/lib/study-agent/types";
import { studyViewSearch } from "@/lib/study-agent/navigation";
import { StudyAgentHeader } from "./StudyAgentHeader";
import { StudyChat } from "./StudyChat";
import { StudyComposer } from "./StudyComposer";
import { StudyContextPanel } from "./StudyContextPanel";
import { StudyProgressPanel } from "./StudyProgressPanel";
import { StudyAgentSidebar, StudyChatList } from "./StudySidebar";
import { StudyQuickActions, type StudyQuickAction } from "./StudyQuickActions";
import { StudyCalendarView } from "./views/CalendarView";
import { StudyCollectionsView } from "./views/CollectionsView";
import { StudyHomeView } from "./views/HomeView";
import { StudyLibraryView } from "./views/LibraryView";
import { StudyProgressView } from "./views/ProgressView";
import { StudySettingsView } from "./views/SettingsView";
import { StudyWorkView } from "./views/WorkView";

function WorkspaceLoading({
  error,
  onRetry,
  onSignOut,
}: {
  error?: string | null;
  onRetry?: () => void;
  onSignOut?: () => void;
}) {
  return (
    <div className="flex min-h-[60vh] flex-1 items-center justify-center p-6 text-foreground">
      <div className="flex max-w-md flex-col items-center gap-4 text-center">
        <span className="grid h-14 w-14 place-items-center rounded-2xl bg-navy text-brand">
          {error ? <AlertTriangle className="h-6 w-6" /> : <GraduationCap className="h-6 w-6" />}
        </span>
        <div>
          <p className="font-display text-lg font-bold">
            SEMSTER <span className="text-primary">AI</span> Study Assistant
          </p>
          {error ? (
            <>
              <p role="alert" className="mt-2 text-sm font-semibold text-destructive">
                Could not open your Study Assistant workspace
              </p>
              <p className="mt-1 text-xs leading-5 text-muted-foreground">{error}</p>
              <div className="mt-4 flex flex-wrap items-center justify-center gap-2">
                <button
                  type="button"
                  onClick={onRetry}
                  className="inline-flex h-10 items-center gap-2 rounded-xl border border-border/70 bg-card px-4 text-sm font-semibold shadow-soft transition hover:bg-muted"
                >
                  <RefreshCw className="h-4 w-4" /> Try again
                </button>
                <button
                  type="button"
                  onClick={onSignOut}
                  className="inline-flex h-10 items-center gap-2 rounded-xl bg-brand px-4 text-sm font-semibold text-navy shadow-soft transition hover:brightness-110"
                >
                  Sign in again
                </button>
              </div>
              <p className="mt-3 text-[11px] leading-4 text-muted-foreground">
                If your session expired or your password still needs to be changed, sign in again
                from the SEMSTER home page.
              </p>
            </>
          ) : (
            <p className="mt-1 flex items-center justify-center gap-2 text-xs text-muted-foreground">
              <Loader2 className="h-3.5 w-3.5 animate-spin" /> Checking your Study Assistant
              workspace.
            </p>
          )}
        </div>
      </div>
    </div>
  );
}

function workFilterFor(view: StudyView): StudyArtifactFilter | null {
  switch (view) {
    case "work":
      return "all";
    case "generated":
      return "generated";
    case "summaries":
      return "summaries";
    case "quizzes":
      return "quizzes";
    case "exams":
      return "exams";
    case "videos":
      return "videos";
    default:
      return null;
  }
}

export function StudyAgentWorkspace({ view }: { view: StudyView }) {
  const session = useSession();
  const navigate = useNavigate();
  const state = useStudyWorkspace();

  const {
    mode,
    previewReason,
    health,
    files,
    selectedFileIds,
    messages,
    sending,
    sendError,
    failedRequest,
    activeAgent,
  } = state;

  useEffect(() => {
    if (session === undefined) return;
    if (session === null) {
      void navigate({ to: "/" });
      return;
    }
    void syncSession(session);
  }, [session, navigate]);

  const go = (next: StudyView) => {
    void navigate({
      to: "/study-assistant",
      search: studyViewSearch(next),
    });
  };

  const ask = (message: string, agent?: StudyAgentChoice) => {
    go("agent");
    void sendMessage(message, agent ? { agent } : {});
  };

  const handleQuickAction = (action: StudyQuickAction) => {
    void sendMessage(action.prompt, { agent: action.agent });
  };

  const handleReconnect = () => {
    void reconnect();
  };

  if (session === undefined || session === null) {
    return <WorkspaceLoading />;
  }

  if (state.sessionKey === null || mode === "loading") {
    return (
      <WorkspaceLoading
        error={state.error}
        onRetry={handleReconnect}
        onSignOut={() => {
          signOut();
          void navigate({ to: "/" });
        }}
      />
    );
  }

  const selectedFiles = files.filter((file) => selectedFileIds.includes(file.id));
  const placeholder =
    activeAgent === "auto"
      ? "Ask anything about your materials..."
      : (STUDY_AGENTS.find((agent) => agent.id === activeAgent)?.placeholder ??
        "Ask anything about your materials...");
  const workFilter = workFilterFor(view);

  return (
    <div className="flex min-h-0 flex-1 flex-col bg-background text-foreground">
      <StudyAgentHeader view={view} onNavigate={go} />

      {mode === "live" && health && !health.llm_configured ? (
        <div
          role="status"
          className="flex shrink-0 items-start gap-2 border-b border-warning/30 bg-warning/10 px-4 py-2 text-xs leading-5 text-foreground/85 sm:px-6"
        >
          <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-warning" />
          <span>
            <strong>Model key not configured:</strong> the live backend is connected, but the
            configured API key is not set on the server, so chat and artifact requests will fail
            until it is configured.
          </span>
        </div>
      ) : null}

      {mode === "live" && health && health.llm_configured && !health.llm_available ? (
        <div
          role="status"
          className="flex shrink-0 items-start gap-2 border-b border-warning/30 bg-warning/10 px-4 py-2 text-xs leading-5 text-foreground/85 sm:px-6"
        >
          <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-warning" />
          <span>
            <strong>Model reported unavailable:</strong> the configured Qwen model could not be
            reached when the backend started. Chat requests may fail until the provider connection
            is restored.
          </span>
        </div>
      ) : null}

      {view === "agent" ? (
        <div className="flex min-h-0 flex-1 flex-col xl:flex-row">
          <aside className="hidden shrink-0 xl:block" aria-label="Chats and course groups">
            <StudyAgentSidebar
              view={view}
              collections={state.collections}
              mode={mode}
              previewReason={previewReason}
              llmConfigured={Boolean(health?.llm_configured)}
              onNavigate={go}
              onReconnect={handleReconnect}
            />
          </aside>
          <div className="flex min-h-0 min-w-0 flex-1 flex-col">
            <details className="group mx-4 mt-3 shrink-0 rounded-2xl border border-border/70 bg-card/80 px-3.5 py-2.5 xl:hidden">
              <summary className="flex cursor-pointer list-none items-center justify-between gap-2 text-xs font-semibold">
                <span>Your chats ({state.conversations.length})</span>
                <ChevronDown className="h-4 w-4 text-muted-foreground transition group-open:rotate-180" />
              </summary>
              <StudyChatList onOpenChat={() => go("agent")} />
            </details>
            <details className="group mx-4 mt-3 shrink-0 rounded-2xl border border-border/70 bg-card/80 px-3.5 py-2.5 xl:hidden">
              <summary className="flex cursor-pointer list-none items-center justify-between gap-2 text-xs font-semibold">
                <span>
                  Study context &amp; progress - {selectedFileIds.length} of {files.length} files
                  selected
                </span>
                <ChevronDown className="h-4 w-4 text-muted-foreground transition group-open:rotate-180" />
              </summary>
              <div className="mt-3 space-y-3">
                <StudyContextPanel onOpenLibrary={() => go("library")} />
                <StudyProgressPanel />
              </div>
            </details>

            <StudyChat
              messages={messages}
              selectedFiles={selectedFiles}
              sending={sending}
              mode={mode}
              activeAgent={activeAgent}
              onRemoveFile={(fileId) => toggleFileSelection(fileId)}
              onSuggestion={(text) => void sendMessage(text)}
              onOpenView={go}
            />

            {sendError ? (
              <div className="shrink-0 px-4 pt-2 sm:px-6">
                <div
                  role="alert"
                  className="mx-auto flex w-full max-w-3xl items-start gap-2.5 rounded-2xl border border-destructive/30 bg-destructive/5 px-3.5 py-3 text-xs leading-5"
                >
                  <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-destructive" />
                  <div className="min-w-0 flex-1">
                    <p className="font-semibold text-destructive">Message not sent</p>
                    <p className="mt-0.5 text-foreground/80">{sendError}</p>
                  </div>
                  {failedRequest ? (
                    <button
                      type="button"
                      onClick={() => void retrySend()}
                      disabled={sending}
                      className="shrink-0 rounded-lg border border-destructive/30 px-2.5 py-1 font-semibold text-destructive transition hover:bg-destructive/10 disabled:opacity-50"
                    >
                      Retry
                    </button>
                  ) : null}
                  <button
                    type="button"
                    aria-label="Dismiss send error"
                    onClick={dismissSendError}
                    className="grid h-6 w-6 shrink-0 place-items-center rounded-lg text-muted-foreground transition hover:bg-muted hover:text-foreground"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            ) : null}

            <div className="shrink-0 border-t border-border/50 bg-card/30 px-4 pb-4 pt-3 sm:px-6 sm:pb-5">
              <div className="mx-auto w-full max-w-3xl space-y-3">
                <StudyQuickActions onAction={handleQuickAction} disabled={sending} />
                <StudyComposer
                  onSend={(message) => void sendMessage(message)}
                  onInterrupt={interruptSending}
                  sending={sending}
                  placeholder={placeholder}
                />
                <p className="hidden text-center text-[11px] leading-4 text-muted-foreground sm:block">
                  {mode === "preview"
                    ? previewReason === "guest"
                      ? "Sample preview - sign in with your Student ID and connect the live backend to use your own files."
                      : "Sample preview - replies and artifacts are fixed examples until the live backend is connected."
                    : "The Study Assistant answers only from your selected ready files and tells you when it cannot."}
                </p>
              </div>
            </div>
          </div>

          <aside className="hidden w-[372px] shrink-0 flex-col gap-4 overflow-y-auto border-s border-border/60 p-4 xl:flex">
            <StudyContextPanel onOpenLibrary={() => go("library")} />
            <StudyProgressPanel />
          </aside>
        </div>
      ) : (
        <div className="min-h-0 flex-1 overflow-y-auto">
          <div className="mx-auto w-full max-w-6xl p-4 sm:p-6 lg:p-8">
            {view === "home" ? <StudyHomeView onNavigate={go} /> : null}
            {view === "library" ? <StudyLibraryView onNavigate={go} /> : null}
            {view === "materials" || view === "collections" ? (
              <StudyCollectionsView onNavigate={go} />
            ) : null}
            {workFilter ? <StudyWorkView onNavigate={go} filter={workFilter} /> : null}
            {view === "progress" ? <StudyProgressView onNavigate={go} onAsk={ask} /> : null}
            {view === "calendar" ? <StudyCalendarView onNavigate={go} onAsk={ask} /> : null}
            {view === "settings" ? <StudySettingsView onNavigate={go} /> : null}
          </div>
        </div>
      )}
    </div>
  );
}
