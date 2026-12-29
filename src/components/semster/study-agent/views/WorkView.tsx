import { useState } from "react";
import {
  CircleHelp,
  ClipboardList,
  Eye,
  FileText,
  FolderOpen,
  Globe,
  ListChecks,
  MessageSquare,
  Trash2,
  Video,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { toast } from "sonner";
import {
  deleteArtifactById,
  deleteConversationById,
  selectConversation,
  useStudyWorkspace,
} from "@/lib/study-agent/store";
import { formatDate } from "@/lib/study-agent/sample";
import type { StudyArtifact, StudyArtifactFilter, StudyView } from "@/lib/study-agent/types";
import { StudyArtifactCard } from "../StudyArtifactCard";
import { StudyBadge } from "../shared";

const ARTIFACT_META: Record<string, { label: string; icon: LucideIcon }> = {
  summary: { label: "Summary", icon: FileText },
  quiz: { label: "Quiz", icon: CircleHelp },
  exam: { label: "Exam paper", icon: ClipboardList },
  video_plan: { label: "Video lesson plan", icon: Video },
  course_recommendations: { label: "Course recommendations", icon: Globe },
  course_search: { label: "Course recommendations", icon: Globe },
};

const FILTER_COPY: Record<
  StudyArtifactFilter,
  { heading: string; subtitle: string; empty: string; emptyHint: string }
> = {
  all: {
    heading: "Generated Content",
    subtitle:
      "Summaries, quizzes, exam papers, video lessons and verified course searches created in this workspace.",
    empty: "No generated content yet",
    emptyHint:
      "Use a quick action in Study Chat - summarize, quiz, exam, video lesson or find similar courses.",
  },
  generated: {
    heading: "Generated Content",
    subtitle:
      "Every summary, quiz, exam paper, video lesson and verified course search created in this workspace.",
    empty: "No generated content yet",
    emptyHint:
      "Use a quick action in Study Chat - summarize, quiz, exam, video lesson or find similar courses.",
  },
  summaries: {
    heading: "Summaries",
    subtitle: "Document summaries generated from your selected study materials.",
    empty: "No summaries yet",
    emptyHint: "Open Study Chat, select a file, and ask for a summary or revision notes.",
  },
  quizzes: {
    heading: "Quizzes",
    subtitle: "Practice quizzes generated from your study materials.",
    empty: "No quizzes yet",
    emptyHint: "Open Study Chat, select a file, and ask the Quiz agent to test you.",
  },
  exams: {
    heading: "Exams",
    subtitle: "Mock exam papers with mark schemes generated from your materials.",
    empty: "No exams yet",
    emptyHint: "Open Study Chat, select your files, and ask for a mock exam.",
  },
  videos: {
    heading: "Video Lessons",
    subtitle: "Narrated video lessons rendered from your study materials.",
    empty: "No video lessons yet",
    emptyHint:
      "Open Study Chat, select a file, and ask the Video Lesson agent to turn it into a lesson.",
  },
};

function filterArtifacts(
  artifacts: StudyArtifact[],
  filter: StudyArtifactFilter,
): StudyArtifact[] {
  switch (filter) {
    case "summaries":
      return artifacts.filter((artifact) => artifact.type === "summary");
    case "quizzes":
      return artifacts.filter((artifact) => artifact.type === "quiz");
    case "exams":
      return artifacts.filter((artifact) => artifact.type === "exam");
    case "videos":
      return artifacts.filter(
        (artifact) => artifact.type === "video_plan" || artifact.type === "video",
      );
    default:
      // Choice prompts are transient questions, not generated content.
      return artifacts.filter((artifact) => artifact.type !== "choice_prompt");
  }
}

export function StudyWorkView({
  onNavigate,
  filter = "all",
}: {
  onNavigate: (view: StudyView) => void;
  filter?: StudyArtifactFilter;
}) {
  const { conversations, artifacts, files, mode, activeConversationId } = useStudyWorkspace();
  const copy = FILTER_COPY[filter];
  const visibleArtifacts = filterArtifacts(artifacts, filter);
  const showConversations = filter === "all";
  const [expanded, setExpanded] = useState<Set<string>>(new Set());
  const [confirmConversation, setConfirmConversation] = useState<string | null>(null);
  const [confirmArtifact, setConfirmArtifact] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  const fileNames = (ids: string[]): string[] =>
    ids
      .map((id) => files.find((file) => file.id === id)?.name)
      .filter((name): name is string => Boolean(name));

  const openConversation = async (id: string) => {
    if (busyId) return;
    setBusyId(id);
    try {
      await selectConversation(id);
      onNavigate("agent");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "The conversation could not be opened.");
    } finally {
      setBusyId(null);
    }
  };

  const removeConversation = async (id: string) => {
    if (confirmConversation !== id) {
      setConfirmConversation(id);
      return;
    }
    setBusyId(id);
    try {
      await deleteConversationById(id);
      setConfirmConversation(null);
      toast.success("Conversation deleted.");
    } catch (error) {
      toast.error(
        error instanceof Error ? error.message : "The conversation could not be deleted.",
      );
    } finally {
      setBusyId(null);
    }
  };

  const toggleArtifact = (id: string) => {
    setExpanded((previous) => {
      const next = new Set(previous);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const removeArtifact = async (artifact: StudyArtifact) => {
    if (confirmArtifact !== artifact.id) {
      setConfirmArtifact(artifact.id);
      return;
    }
    setBusyId(artifact.id);
    try {
      await deleteArtifactById(artifact.id);
      setConfirmArtifact(null);
      setExpanded((previous) => {
        const next = new Set(previous);
        next.delete(artifact.id);
        return next;
      });
      toast.success("Artifact deleted.");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "The artifact could not be deleted.");
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="space-y-6">
      {showConversations ? (
      <section className="space-y-3">
        <div className="flex flex-wrap items-end justify-between gap-2">
          <div>
            <h2 className="flex items-center gap-2 font-display text-lg font-bold">
              <MessageSquare className="h-5 w-5 text-primary" /> Conversations
            </h2>
            <p className="mt-0.5 text-sm text-muted-foreground">
              Reopen any chat to continue with its study context.
            </p>
          </div>
          {mode === "preview" ? <StudyBadge tone="warning">Sample preview data</StudyBadge> : null}
        </div>

        {conversations.length ? (
          <ul className="space-y-2.5">
            {conversations.map((conversation) => {
              const names = fileNames(conversation.file_ids);
              const active = conversation.id === activeConversationId;
              const confirming = confirmConversation === conversation.id;
              return (
                <li
                  key={conversation.id}
                  className="flex flex-wrap items-center gap-3 rounded-2xl border border-border/70 bg-card p-3.5 shadow-soft sm:p-4"
                >
                  <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-primary/10 text-primary">
                    <MessageSquare className="h-4 w-4" />
                  </span>
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <p className="truncate text-sm font-semibold">{conversation.title}</p>
                      {active ? <StudyBadge tone="primary">Open</StudyBadge> : null}
                    </div>
                    <p className="mt-0.5 text-xs text-muted-foreground">
                      Updated {formatDate(conversation.updated_at)}
                      {names.length ? ` · ${names.join(", ")}` : " · No files attached"}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => void openConversation(conversation.id)}
                      disabled={busyId === conversation.id}
                      className="inline-flex h-9 items-center gap-1.5 rounded-xl border border-primary/30 px-3 text-xs font-semibold text-primary transition hover:bg-primary/5 disabled:opacity-50"
                    >
                      <FolderOpen className="h-3.5 w-3.5" /> Open chat
                    </button>
                    <button
                      type="button"
                      onClick={() => void removeConversation(conversation.id)}
                      disabled={busyId === conversation.id}
                      className={
                        confirming
                          ? "inline-flex h-9 items-center gap-1.5 rounded-xl border border-destructive bg-destructive px-3 text-xs font-semibold text-white transition hover:bg-destructive/90"
                          : "inline-flex h-9 items-center gap-1.5 rounded-xl border border-destructive/25 px-3 text-xs font-semibold text-destructive transition hover:bg-destructive/5"
                      }
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                      {confirming ? "Confirm delete" : "Delete"}
                    </button>
                  </div>
                </li>
              );
            })}
          </ul>
        ) : (
          <div className="rounded-2xl border border-dashed bg-card/60 px-5 py-9 text-center">
            <span className="mx-auto grid h-10 w-10 place-items-center rounded-xl bg-accent text-accent-foreground">
              <MessageSquare className="h-4 w-4" />
            </span>
            <p className="mt-2 font-semibold">No conversations yet</p>
            <p className="mt-1 text-sm text-muted-foreground">
              Ask the Study Assistant a question and your chat will appear here.
            </p>
          </div>
        )}
      </section>
      ) : null}

      <section className="space-y-3">
        <div>
          <h2 className="flex items-center gap-2 font-display text-lg font-bold">
            <ListChecks className="h-5 w-5 text-primary" /> {copy.heading}
          </h2>
          <p className="mt-0.5 text-sm text-muted-foreground">{copy.subtitle}</p>
        </div>

        {visibleArtifacts.length ? (
          <ul className="space-y-2.5">
            {visibleArtifacts.map((artifact) => {
              const meta = ARTIFACT_META[artifact.type] ?? { label: artifact.type, icon: FileText };
              const Icon = meta.icon;
              const open = expanded.has(artifact.id);
              const confirming = confirmArtifact === artifact.id;
              const fileNames = artifact.metadata.file_names ?? [];
              return (
                <li
                  key={artifact.id}
                  className="rounded-2xl border border-border/70 bg-card p-3.5 shadow-soft sm:p-4"
                >
                  <div className="flex flex-wrap items-start gap-3">
                    <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-accent text-accent-foreground">
                      <Icon className="h-4 w-4" />
                    </span>
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <p className="min-w-0 truncate text-sm font-semibold">{artifact.title}</p>
                        <StudyBadge tone="primary">{meta.label}</StudyBadge>
                        {artifact.sample ? (
                          <StudyBadge tone="warning">Sample preview</StudyBadge>
                        ) : null}
                        {artifact.type === "video_plan" ? (
                          artifact.metadata.render_state === "completed" ? (
                            <StudyBadge tone="success">Video rendered</StudyBadge>
                          ) : artifact.metadata.render_state === "failed" ||
                            artifact.status === "FAILED" ? (
                            <StudyBadge tone="danger">Rendering failed</StudyBadge>
                          ) : artifact.metadata.render_state === "rendering" ||
                            artifact.metadata.render_state === "queued" ? (
                            <StudyBadge tone="warning">Rendering video...</StudyBadge>
                          ) : (
                            <StudyBadge tone="muted">Script only · not rendered</StudyBadge>
                          )
                        ) : null}
                      </div>
                      <p className="mt-0.5 text-xs text-muted-foreground">
                        {formatDate(artifact.created_at)}
                        {fileNames.length ? ` · ${fileNames.join(", ")}` : ""}
                      </p>
                    </div>
                    <div className="flex flex-wrap items-center gap-2">
                      <button
                        type="button"
                        onClick={() => toggleArtifact(artifact.id)}
                        aria-expanded={open}
                        className="inline-flex h-9 items-center gap-1.5 rounded-xl border border-primary/30 px-3 text-xs font-semibold text-primary transition hover:bg-primary/5"
                      >
                        <Eye className="h-3.5 w-3.5" /> {open ? "Hide" : "Preview"}
                      </button>
                      <button
                        type="button"
                        onClick={() => void removeArtifact(artifact)}
                        disabled={busyId === artifact.id}
                        className={
                          confirming
                            ? "inline-flex h-9 items-center gap-1.5 rounded-xl border border-destructive bg-destructive px-3 text-xs font-semibold text-white transition hover:bg-destructive/90"
                            : "inline-flex h-9 items-center gap-1.5 rounded-xl border border-destructive/25 px-3 text-xs font-semibold text-destructive transition hover:bg-destructive/5"
                        }
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                        {confirming ? "Confirm delete" : "Delete"}
                      </button>
                    </div>
                  </div>
                  {open ? (
                    <div className="mt-3.5 border-t border-border/60 pt-3.5">
                      <StudyArtifactCard artifact={artifact} />
                    </div>
                  ) : null}
                </li>
              );
            })}
          </ul>
        ) : (
          <div className="rounded-2xl border border-dashed bg-card/60 px-5 py-9 text-center">
            <span className="mx-auto grid h-10 w-10 place-items-center rounded-xl bg-accent text-accent-foreground">
              <ListChecks className="h-4 w-4" />
            </span>
            <p className="mt-2 font-semibold">{copy.empty}</p>
            <p className="mt-1 text-sm text-muted-foreground">{copy.emptyHint}</p>
          </div>
        )}
      </section>
    </div>
  );
}
