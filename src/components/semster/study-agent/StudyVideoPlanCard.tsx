import { Clock, Film, ListChecks, PlayCircle } from "lucide-react";
import type { StudyArtifact } from "@/lib/study-agent/types";
import { StudyBadge } from "./shared";

function formatTime(totalSeconds: number): string {
  const safe = Math.max(0, Math.round(totalSeconds));
  const minutes = Math.floor(safe / 60);
  const seconds = safe % 60;
  return `${minutes}:${seconds.toString().padStart(2, "0")}`;
}

export function StudyVideoPlanCard({ artifact }: { artifact: StudyArtifact }) {
  const scenes = artifact.metadata.scenes ?? [];
  const objectives = artifact.metadata.learning_objectives ?? [];
  const duration = artifact.metadata.duration_minutes;
  const renderState = artifact.metadata["render_state"];
  const note =
    artifact.metadata.note ??
    "Script and scene plan only. Audio narration and video rendering are not connected yet.";

  return (
    <div className="space-y-4 rounded-2xl border bg-card p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="grid h-9 w-9 place-items-center rounded-xl bg-primary/10 text-primary">
            <Film className="h-4 w-4" />
          </span>
          <div>
            <p className="font-display text-base font-bold">{artifact.title}</p>
            <p className="flex items-center gap-1 text-xs text-muted-foreground">
              <Clock className="h-3.5 w-3.5" /> {duration ?? "—"} min lesson plan · {scenes.length}{" "}
              scenes
            </p>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          {artifact.sample ? <StudyBadge tone="warning">Sample preview lesson</StudyBadge> : null}
          <StudyBadge tone="warning">Script only · not rendered</StudyBadge>
        </div>
      </div>

      <div className="rounded-xl border border-warning/30 bg-warning/10 px-3 py-2.5 text-xs leading-5 text-foreground/85">
        {renderState === "completed" ? "Render completed." : note}
      </div>

      {objectives.length ? (
        <div className="space-y-1.5">
          <p className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
            <ListChecks className="h-3.5 w-3.5" /> Learning objectives
          </p>
          <ul className="space-y-1 ps-5 text-sm leading-6 list-disc marker:text-primary">
            {objectives.map((objective, index) => (
              <li key={`${artifact.id}-objective-${index}`}>{objective}</li>
            ))}
          </ul>
        </div>
      ) : null}

      {scenes.length ? (
        <div className="space-y-2.5">
          <p className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
            Scene breakdown
          </p>
          <ol className="space-y-2.5">
            {scenes.map((scene) => (
              <li
                key={`${artifact.id}-scene-${scene.index}`}
                className="rounded-xl border bg-background/60 p-3"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="flex items-center gap-2 text-sm font-semibold">
                    <span className="grid h-6 w-6 place-items-center rounded-lg bg-primary/10 text-[11px] font-bold text-primary">
                      {scene.index}
                    </span>
                    {scene.title}
                  </p>
                  <span className="inline-flex items-center gap-1 rounded-full bg-muted px-2 py-0.5 font-mono text-[11px] text-muted-foreground">
                    <PlayCircle className="h-3 w-3" />
                    {formatTime(scene.start_seconds)} – {formatTime(scene.end_seconds)}
                  </span>
                </div>
                {scene.visual ? (
                  <p className="mt-2 text-xs leading-5 text-muted-foreground">
                    <span className="font-semibold text-foreground/80">Visual: </span>
                    {scene.visual}
                  </p>
                ) : null}
                {scene.narration ? (
                  <p className="mt-2 rounded-lg bg-muted/40 px-2.5 py-2 text-sm leading-6">
                    <span className="font-semibold">Narration: </span>
                    {scene.narration}
                  </p>
                ) : null}
                {scene.on_screen_text.length ? (
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {scene.on_screen_text.map((text, textIndex) => (
                      <span
                        key={`${scene.index}-text-${textIndex}`}
                        className="rounded-lg border bg-card px-2 py-1 text-[11px] text-foreground/80"
                      >
                        {text}
                      </span>
                    ))}
                  </div>
                ) : null}
              </li>
            ))}
          </ol>
        </div>
      ) : (
        <p className="text-sm text-muted-foreground">No scenes were included in this plan.</p>
      )}
    </div>
  );
}
