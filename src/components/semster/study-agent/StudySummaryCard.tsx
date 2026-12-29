import { ArrowUpRight, FileText } from "lucide-react";
import type { StudyArtifact, StudyView } from "@/lib/study-agent/types";
import { formatDate } from "@/lib/study-agent/sample";
import { StudyBadge } from "./shared";

export function StudySummaryCard({
  artifact,
  onOpenView,
}: {
  artifact: StudyArtifact;
  onOpenView?: ((view: StudyView) => void) | undefined;
}) {
  const fileNames = artifact.metadata.file_names ?? [];
  const scope = artifact.metadata["scope"];

  return (
    <div className="space-y-3 rounded-2xl border border-border/70 bg-background/60 p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="flex min-w-0 items-center gap-2.5">
          <span className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-accent text-accent-foreground">
            <FileText className="h-4 w-4" />
          </span>
          <div className="min-w-0">
            <p className="truncate font-display text-base font-bold">{artifact.title}</p>
            <p className="text-xs text-muted-foreground">
              Revision summary · {formatDate(artifact.created_at)}
            </p>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          {artifact.sample ? <StudyBadge tone="warning">Sample preview</StudyBadge> : null}
          <StudyBadge tone={artifact.status === "READY" ? "success" : "muted"}>
            {artifact.status === "READY" ? "Ready" : artifact.status}
          </StudyBadge>
        </div>
      </div>

      {fileNames.length ? (
        <p className="text-sm leading-6 text-muted-foreground">
          <span className="font-semibold text-foreground/80">Based on: </span>
          {fileNames.join(", ")}
        </p>
      ) : null}
      {typeof scope === "string" && scope !== "sample-preview" ? (
        <p className="text-xs text-muted-foreground">Scope: {scope}</p>
      ) : null}

      {onOpenView ? (
        <button
          type="button"
          onClick={() => onOpenView("work")}
          className="inline-flex items-center gap-1.5 rounded-lg text-xs font-semibold text-primary transition hover:underline"
        >
          Open in Generated Content <ArrowUpRight className="h-3.5 w-3.5" />
        </button>
      ) : null}
    </div>
  );
}
