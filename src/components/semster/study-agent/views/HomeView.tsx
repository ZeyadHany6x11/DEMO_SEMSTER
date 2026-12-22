import {
  ArrowRight,
  BrainCircuit,
  CircleHelp,
  ClipboardList,
  FileText,
  FolderOpen,
  Globe,
  GraduationCap,
  Layers,
  LibraryBig,
  ListChecks,
  MessageSquare,
  Sparkles,
  UploadCloud,
  Video,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { setActiveAgent, useStudyWorkspace } from "@/lib/study-agent/store";
import { STUDY_AGENTS, type StudyAgentId, type StudyView } from "@/lib/study-agent/types";
import { cn } from "@/lib/utils";
import { StudyBadge } from "../shared";

const AGENT_ICONS: Record<StudyAgentId, LucideIcon> = {
  tutor: GraduationCap,
  summarizer: FileText,
  quiz: CircleHelp,
  exam: ClipboardList,
  course_search: Globe,
  video: Video,
};

export function StudyHomeView({ onNavigate }: { onNavigate: (view: StudyView) => void }) {
  const { files, artifacts, conversations, selectedFileIds, progress, mode, previewReason } =
    useStudyWorkspace();

  const ready = files.filter(
    (file) => file.status === "READY" || file.status === "PARTIALLY_PROCESSED",
  ).length;
  const isPreview = mode === "preview";

  const stats: Array<{ label: string; value: string; hint: string; icon: LucideIcon }> = [
    {
      label: "Study files",
      value: `${ready}/${files.length}`,
      hint: "ready for chat",
      icon: LibraryBig,
    },
    {
      label: "In Study context",
      value: String(selectedFileIds.length),
      hint: "selected for your next question",
      icon: Layers,
    },
    {
      label: "My Work artifacts",
      value: String(artifacts.length),
      hint: "summaries, quizzes, exams and plans",
      icon: ListChecks,
    },
    {
      label: "Conversations",
      value: String(conversations.length),
      hint: "saved chats in this workspace",
      icon: MessageSquare,
    },
  ];

  const flow = [
    {
      icon: UploadCloud,
      title: "1 · Add materials",
      body: "Upload lecture notes or slides in My Library. Text is extracted and indexed per student.",
      view: "library" as StudyView,
    },
    {
      icon: Layers,
      title: "2 · Choose context",
      body: "Pick the files to study in Study context, so answers come from the right material.",
      view: "agent" as StudyView,
    },
    {
      icon: Sparkles,
      title: "3 · Ask or create",
      body: "Chat with the tutor, or make summaries, quizzes, exams, lesson plans and course searches.",
      view: "agent" as StudyView,
    },
    {
      icon: FolderOpen,
      title: "4 · Review your work",
      body: "Reopen artifacts and past chats from My Work, and follow topic progress.",
      view: "work" as StudyView,
    },
  ];

  return (
    <div className="space-y-6">
      <section className="overflow-hidden rounded-3xl border border-primary/15 bg-gradient-to-br from-primary/[0.08] via-card to-card p-5 shadow-soft sm:p-7">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0 max-w-2xl">
            <p className="flex flex-wrap items-center gap-2 text-xs font-semibold uppercase tracking-wider text-primary">
              <Sparkles className="h-3.5 w-3.5" /> Study Agent workspace
              {isPreview ? <StudyBadge tone="warning">Sample preview</StudyBadge> : null}
            </p>
            <h2 className="mt-2 font-display text-2xl font-bold leading-tight sm:text-3xl">
              Study from your own materials, step by step.
            </h2>
            <p className="mt-2 text-sm leading-6 text-muted-foreground">
              {isPreview
                ? previewReason === "guest"
                  ? "You are exploring the Study Agent with fixed sample files and answers. Sign in with your Student ID to upload materials, keep conversations and create real artifacts."
                  : "The Python Study Agent backend is not reachable right now, so this workspace shows labelled sample data only. Nothing on this page was generated from your files."
                : "The Python Study Agent is connected. Upload your PDF, DOCX, PPTX or XLSX files, choose them in Study context, and ask the Qwen-powered agents for help."}
            </p>
            <div className="mt-4 flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() => onNavigate("agent")}
                className="inline-flex h-10 items-center gap-2 rounded-xl bg-gradient-to-br from-primary to-[#6d4df5] px-4 text-sm font-semibold text-white shadow-glow transition hover:brightness-110"
              >
                <Sparkles className="h-4 w-4" /> Open Study Agent
              </button>
              <button
                type="button"
                onClick={() => onNavigate("library")}
                className="inline-flex h-10 items-center gap-2 rounded-xl border border-primary/30 bg-card px-4 text-sm font-semibold text-primary transition hover:bg-primary/5"
              >
                <LibraryBig className="h-4 w-4" /> My Library
              </button>
            </div>
          </div>
          <div className="rounded-2xl border bg-card/80 p-4 text-xs leading-5 text-muted-foreground shadow-soft">
            <p className="font-semibold text-foreground">Current material progress</p>
            <p className="mt-1 font-display text-3xl font-bold text-primary">
              {progress?.percent ?? 0}%
            </p>
            <p>
              {progress
                ? `${progress.completed} of ${progress.total} topics completed`
                : "No progress topics recorded yet"}
            </p>
          </div>
        </div>
      </section>

      <section aria-label="Workspace summary" className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {stats.map(({ label, value, hint, icon: Icon }) => (
          <div key={label} className="rounded-2xl border bg-card p-4 shadow-soft">
            <div className="flex items-center justify-between gap-2">
              <p className="text-xs font-semibold text-muted-foreground">{label}</p>
              <span className="grid h-8 w-8 place-items-center rounded-xl bg-primary/10 text-primary">
                <Icon className="h-4 w-4" />
              </span>
            </div>
            <p className="mt-2 font-display text-2xl font-bold">{value}</p>
            <p className="mt-0.5 text-[11px] leading-4 text-muted-foreground">{hint}</p>
          </div>
        ))}
      </section>

      <section className="space-y-3">
        <div>
          <h2 className="font-display text-lg font-bold">Agents in this workspace</h2>
          <p className="mt-0.5 text-sm text-muted-foreground">
            Each capability runs in its own module with a dedicated instruction file on the backend.
            Auto routing picks one from your question, or choose it from the header menu.
          </p>
        </div>
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {STUDY_AGENTS.map((agent) => {
            const Icon = AGENT_ICONS[agent.id];
            return (
              <button
                key={agent.id}
                type="button"
                onClick={() => {
                  setActiveAgent(agent.id);
                  onNavigate("agent");
                }}
                className="group rounded-2xl border bg-card p-4 text-start shadow-soft transition hover:-translate-y-0.5 hover:border-primary/40 hover:shadow-glow"
              >
                <div className="flex items-start justify-between gap-3">
                  <span className="grid h-10 w-10 place-items-center rounded-xl bg-primary/10 text-primary">
                    <Icon className="h-5 w-5" />
                  </span>
                  <ArrowRight className="h-4 w-4 text-muted-foreground transition group-hover:translate-x-0.5 group-hover:text-primary" />
                </div>
                <p className="mt-3 font-display text-base font-bold">{agent.label}</p>
                <p className="mt-1 text-sm leading-6 text-muted-foreground">{agent.description}</p>
                <p className="mt-2 text-[11px] text-muted-foreground/80">
                  Prompt hint: “{agent.placeholder}”
                </p>
              </button>
            );
          })}
        </div>
      </section>

      <section className="space-y-3">
        <h2 className="font-display text-lg font-bold">How the workspace fits together</h2>
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {flow.map(({ icon: Icon, title, body, view }) => (
            <button
              key={title}
              type="button"
              onClick={() => onNavigate(view)}
              className={cn(
                "rounded-2xl border bg-card p-4 text-start shadow-soft transition hover:border-primary/40",
              )}
            >
              <span className="grid h-9 w-9 place-items-center rounded-xl bg-info-soft text-info">
                <Icon className="h-4 w-4" />
              </span>
              <p className="mt-3 text-sm font-semibold">{title}</p>
              <p className="mt-1 text-xs leading-5 text-muted-foreground">{body}</p>
            </button>
          ))}
        </div>
      </section>

      {isPreview ? (
        <p className="rounded-2xl border border-warning/30 bg-warning/10 px-4 py-3 text-xs leading-5 text-foreground/80">
          <strong>Sample preview:</strong> the files, counts, progress and answers shown across this
          workspace are fixed browser samples. They are not read from or saved to any student
          account.
        </p>
      ) : null}
    </div>
  );
}
