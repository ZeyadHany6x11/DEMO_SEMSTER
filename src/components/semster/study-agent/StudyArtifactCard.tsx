import { useState } from "react";
import { Download, FileText, Loader2 } from "lucide-react";
import { downloadArtifact } from "@/lib/study-agent/api";
import type { StudyArtifact, StudyView } from "@/lib/study-agent/types";
import { StudyChoicePrompt } from "./StudyChoicePrompt";
import { StudyCourseResultsCard } from "./StudyCourseResultsCard";
import { StudyExamCard } from "./StudyExamCard";
import { StudyQuizCard } from "./StudyQuizCard";
import { StudySummaryCard } from "./StudySummaryCard";
import { StudyVideoPlanCard } from "./StudyVideoPlanCard";

/** Download bar shown under every generated artifact (PDF/Word/PPTX/Markdown). */
function ArtifactDownloadBar({ artifact }: { artifact: StudyArtifact }) {
  const [busy, setBusy] = useState<"pdf" | "docx" | "pptx" | "md" | null>(null);
  const [error, setError] = useState<string | null>(null);
  if (artifact.sample) return null;

  async function download(format: "pdf" | "docx" | "pptx" | "md") {
    setBusy(format);
    setError(null);
    try {
      await downloadArtifact(artifact.id, format, artifact.title);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Download failed.");
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="mt-2 flex flex-wrap items-center gap-2">
      {(
        [
          ["pdf", "PDF"],
          ["docx", "Word"],
          ["pptx", "PPTX"],
          ["md", "MD"],
        ] as const
      ).map(([format, label]) => (
        <button
          key={format}
          type="button"
          disabled={busy !== null}
          onClick={() => void download(format)}
          className="inline-flex items-center gap-1.5 rounded-full border border-border/70 bg-background/70 px-3 py-1.5 text-xs font-semibold text-foreground/85 transition hover:bg-accent hover:text-accent-foreground disabled:opacity-60"
        >
          {busy === format ? (
            <Loader2 className="h-3.5 w-3.5 animate-spin" />
          ) : (
            <Download className="h-3.5 w-3.5" />
          )}
          Download {label}
        </button>
      ))}
      {error ? <span className="text-xs text-destructive">{error}</span> : null}
    </div>
  );
}

/**
 * Single dispatcher for every artifact type returned by the Study Agent.
 * Each capability keeps its own card component, and every generated file
 * can be downloaded as PDF, Word, PPTX or Markdown.
 */
export function StudyArtifactCard({
  artifact,
  onOpenView,
}: {
  artifact: StudyArtifact;
  onOpenView?: ((view: StudyView) => void) | undefined;
}) {
  let card: React.ReactNode;
  switch (artifact.type) {
    case "choice_prompt":
      card = <StudyChoicePrompt artifact={artifact} />;
      break;
    case "quiz":
      card = <StudyQuizCard artifact={artifact} />;
      break;
    case "exam":
      card = <StudyExamCard artifact={artifact} />;
      break;
    case "video_plan":
      card = <StudyVideoPlanCard artifact={artifact} />;
      break;
    case "course_recommendations":
    case "course_search":
      card = <StudyCourseResultsCard artifact={artifact} />;
      break;
    case "summary":
      card = <StudySummaryCard artifact={artifact} onOpenView={onOpenView} />;
      break;
    default:
      card = (
        <div className="flex items-start gap-2.5 rounded-2xl border border-border/70 bg-background/60 p-4">
          <span className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-accent text-accent-foreground">
            <FileText className="h-4 w-4" />
          </span>
          <div className="min-w-0">
            <p className="truncate text-sm font-semibold">{artifact.title}</p>
            <p className="mt-0.5 text-xs text-muted-foreground">
              {artifact.type} · {artifact.status}
            </p>
          </div>
        </div>
      );
  }
  return (
    <div>
      {card}
      {artifact.type === "choice_prompt" ? null : <ArtifactDownloadBar artifact={artifact} />}
    </div>
  );
}
