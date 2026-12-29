import { FileText } from "lucide-react";
import type { StudyArtifact, StudyView } from "@/lib/study-agent/types";
import { StudyCourseResultsCard } from "./StudyCourseResultsCard";
import { StudyExamCard } from "./StudyExamCard";
import { StudyQuizCard } from "./StudyQuizCard";
import { StudySummaryCard } from "./StudySummaryCard";
import { StudyVideoPlanCard } from "./StudyVideoPlanCard";

/**
 * Single dispatcher for every artifact type returned by the Study Agent.
 * Each capability keeps its own card component.
 */
export function StudyArtifactCard({
  artifact,
  onOpenView,
}: {
  artifact: StudyArtifact;
  onOpenView?: ((view: StudyView) => void) | undefined;
}) {
  switch (artifact.type) {
    case "quiz":
      return <StudyQuizCard artifact={artifact} />;
    case "exam":
      return <StudyExamCard artifact={artifact} />;
    case "video_plan":
      return <StudyVideoPlanCard artifact={artifact} />;
    case "course_recommendations":
    case "course_search":
      return <StudyCourseResultsCard artifact={artifact} />;
    case "summary":
      return <StudySummaryCard artifact={artifact} onOpenView={onOpenView} />;
    default:
      return (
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
}
