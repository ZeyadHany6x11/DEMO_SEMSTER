import { useEffect, useState } from "react";
import { AlertTriangle, Clock, Download, Film, ListChecks, Loader2, PlayCircle } from "lucide-react";
import { downloadSlides, fetchArtifactMedia } from "@/lib/study-agent/api";
import type { StudyArtifact } from "@/lib/study-agent/types";
import { StudyBadge } from "./shared";

function formatTime(totalSeconds: number): string {
  const safe = Math.max(0, Math.round(totalSeconds));
  const minutes = Math.floor(safe / 60);
  const seconds = safe % 60;
  return `${minutes}:${seconds.toString().padStart(2, "0")}`;
}

function formatSize(bytes?: number): string {
  if (!bytes || bytes <= 0) return "";
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

/** Scene visual is a label string; older artifacts stored structured data. */
function visualLabel(visual: unknown): string {
  if (typeof visual === "string") return visual;
  if (visual && typeof visual === "object") {
    const data = visual as { type?: unknown; items?: unknown; equation?: unknown };
    if (typeof data.equation === "string" && data.equation) return `Equation: ${data.equation}`;
    if (Array.isArray(data.items) && data.items.length) {
      return data.items.map(String).join(data.type === "flow" ? " → " : " · ");
    }
    if (typeof data.type === "string") return data.type.replace(/_/g, " ");
  }
  return "";
}

function downloadName(title: string): string {
  const slug = title
    .replace(/[^A-Za-z0-9-_ ]+/g, "")
    .trim()
    .replace(/\s+/g, "-")
    .slice(0, 60);
  return `${slug || "lesson"}.mp4`;
}

export function StudyVideoPlanCard({ artifact }: { artifact: StudyArtifact }) {
  const scenes = artifact.metadata.scenes ?? [];
  const objectives = artifact.metadata.learning_objectives ?? [];
  const duration = artifact.metadata.duration_minutes;
  const isSample = artifact.sample === true;
  const renderState =
    typeof artifact.metadata.render_state === "string" ? artifact.metadata.render_state : "";
  const renderError =
    typeof artifact.metadata.render_error === "string" ? artifact.metadata.render_error : "";
  const renderProgress =
    typeof artifact.metadata.render_progress === "number"
      ? Math.max(0, Math.min(100, artifact.metadata.render_progress))
      : null;
  const note =
    typeof artifact.metadata.note === "string"
      ? artifact.metadata.note
      : "Script and scene plan only. No rendered video file exists for this plan.";
  const completed = renderState === "completed" && !isSample;
  const failed = renderState === "failed" || artifact.status === "FAILED";
  const rendering =
    !isSample && !completed && !failed && (renderState === "queued" || renderState === "rendering");
  const videoMeta = artifact.metadata.video;

  const [slidesBusy, setSlidesBusy] = useState<string | null>(null);
  const [slidesError, setSlidesError] = useState<string | null>(null);
  const [mediaUrl, setMediaUrl] = useState<string | null>(null);
  const [mediaLoading, setMediaLoading] = useState(false);
  const [mediaError, setMediaError] = useState<string | null>(null);

  useEffect(() => {
    if (!completed) {
      setMediaUrl(null);
      setMediaError(null);
      setMediaLoading(false);
      return;
    }
    let cancelled = false;
    let objectUrl: string | null = null;
    setMediaLoading(true);
    setMediaError(null);
    fetchArtifactMedia(artifact.id)
      .then((blob) => {
        if (cancelled) return;
        objectUrl = URL.createObjectURL(blob);
        setMediaUrl(objectUrl);
      })
      .catch((error: unknown) => {
        if (cancelled) return;
        setMediaError(
          error instanceof Error && error.message
            ? error.message
            : "The rendered video could not be loaded.",
        );
      })
      .finally(() => {
        if (!cancelled) setMediaLoading(false);
      });
    return () => {
      cancelled = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [artifact.id, completed]);

  const statusCopy = completed
    ? note || "Video rendered."
    : failed
      ? renderError || note || "Video rendering failed."
      : note;

  return (
    <div className="space-y-4 rounded-2xl border border-border/70 bg-background/60 p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="grid h-9 w-9 place-items-center rounded-xl bg-accent text-accent-foreground">
            <Film className="h-4 w-4" />
          </span>
          <div>
            <p className="font-display text-base font-bold">{artifact.title}</p>
            <p className="flex items-center gap-1 text-xs text-muted-foreground">
              <Clock className="h-3.5 w-3.5" /> {duration ?? "-"} min lesson plan · {scenes.length}{" "}
              scenes
            </p>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          {isSample ? <StudyBadge tone="warning">Sample preview lesson</StudyBadge> : null}
          {completed ? (
            <StudyBadge tone="success">Video rendered</StudyBadge>
          ) : failed ? (
            <StudyBadge tone="danger">Rendering failed</StudyBadge>
          ) : rendering ? (
            <StudyBadge tone="warning">
              Rendering video{renderProgress !== null ? ` · ${renderProgress}%` : "..."}
            </StudyBadge>
          ) : (
            <StudyBadge tone="warning">Script only · not rendered</StudyBadge>
          )}
        </div>
      </div>

      <div
        className={
          completed
            ? "rounded-xl border border-success/30 bg-success-soft/70 px-3 py-2.5 text-xs leading-5 text-foreground/85"
            : failed
              ? "flex items-start gap-2 rounded-xl border border-destructive/30 bg-destructive/5 px-3 py-2.5 text-xs leading-5 text-destructive"
              : rendering
                ? "space-y-2 rounded-xl border border-info/30 bg-info-soft/60 px-3 py-2.5 text-xs leading-5 text-foreground/85"
                : "rounded-xl border border-warning/30 bg-warning/10 px-3 py-2.5 text-xs leading-5 text-foreground/85"
        }
      >
        {failed ? <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" /> : null}
        <div className="min-w-0 flex-1 space-y-2">
          <p>{statusCopy}</p>
          {rendering ? (
            <div className="h-1.5 overflow-hidden rounded-full bg-muted">
              <div
                className="h-full rounded-full bg-brand transition-all"
                style={{ width: `${renderProgress ?? 10}%` }}
              />
            </div>
          ) : null}
        </div>
      </div>

      {completed ? (
        <div className="space-y-2.5">
          {mediaLoading ? (
            <div className="flex items-center gap-2 rounded-xl border border-border/70 bg-card px-3 py-4 text-xs text-muted-foreground">
              <Loader2 className="h-4 w-4 animate-spin text-primary" /> Loading the rendered video...
            </div>
          ) : null}
          {mediaError ? (
            <div className="rounded-xl border border-destructive/30 bg-destructive/5 px-3 py-2.5 text-xs leading-5 text-destructive">
              {mediaError}
            </div>
          ) : null}
          {mediaUrl ? (
            <>
              <video
                controls
                preload="metadata"
                src={mediaUrl}
                className="aspect-video w-full rounded-xl border border-border/70 bg-black"
              />
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="text-xs text-muted-foreground">
                  {videoMeta?.duration_seconds
                    ? `Duration ${formatTime(videoMeta.duration_seconds)}`
                    : "Rendered MP4"}
                  {videoMeta?.size_bytes ? ` · ${formatSize(videoMeta.size_bytes)}` : ""}
                  {artifact.metadata.audio_mode === "silent"
                    ? " · silent audio"
                    : artifact.metadata.audio_mode === "partial_narration"
                      ? " · partial narration"
                      : artifact.metadata.audio_mode === "narrated"
                        ? " · narrated"
                        : ""}
                </p>
                <a
                  href={mediaUrl}
                  download={downloadName(artifact.title)}
                  className="inline-flex h-8 items-center gap-1.5 rounded-xl bg-brand px-3 text-xs font-semibold text-navy shadow-soft transition hover:brightness-110"
                >
                  <Download className="h-3.5 w-3.5" /> Download MP4
                </a>
              </div>
            </>
          ) : null}
        </div>
      ) : null}


      {!isSample && scenes.length ? (
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs font-semibold text-muted-foreground">Slides:</span>
          {(["pptx", "pdf", "png"] as const).map((format) => (
            <button
              key={format}
              type="button"
              disabled={slidesBusy !== null}
              onClick={() => {
                setSlidesBusy(format);
                setSlidesError(null);
                downloadSlides(artifact.id, format, artifact.title)
                  .catch((err: unknown) =>
                    setSlidesError(err instanceof Error ? err.message : "Download failed."))
                  .finally(() => setSlidesBusy(null));
              }}
              className="inline-flex h-8 items-center gap-1.5 rounded-xl border border-border/70 bg-card px-3 text-xs font-semibold transition hover:bg-accent disabled:opacity-60"
            >
              {slidesBusy === format ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <Download className="h-3.5 w-3.5" />
              )}
              {format === "png" ? "PNG zip" : format.toUpperCase()}
            </button>
          ))}
          {slidesError ? <span className="text-xs text-destructive">{slidesError}</span> : null}
        </div>
      ) : null}

      {objectives.length ? (
        <div className="space-y-1.5">
          <p className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
            <ListChecks className="h-3.5 w-3.5" /> Learning objectives
          </p>
          <ul className="list-disc space-y-1 ps-5 text-sm leading-6 marker:text-primary">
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
                className="rounded-xl border border-border/70 bg-card p-3"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="flex items-center gap-2 text-sm font-semibold">
                    <span className="grid h-6 w-6 place-items-center rounded-lg bg-accent text-[11px] font-bold text-accent-foreground">
                      {scene.index}
                    </span>
                    {scene.title}
                  </p>
                  <span className="inline-flex items-center gap-1 rounded-full bg-muted px-2 py-0.5 font-mono text-[11px] text-muted-foreground">
                    <PlayCircle className="h-3 w-3" />
                    {formatTime(scene.start_seconds)} - {formatTime(scene.end_seconds)}
                  </span>
                </div>
                {visualLabel(scene.visual) ? (
                  <p className="mt-2 text-xs leading-5 text-muted-foreground">
                    <span className="font-semibold text-foreground/80">Visual: </span>
                    {visualLabel(scene.visual)}
                  </p>
                ) : null}
                {scene.narration ? (
                  <p className="mt-2 rounded-lg bg-muted/50 px-2.5 py-2 text-sm leading-6">
                    <span className="font-semibold">Narration: </span>
                    {scene.narration}
                  </p>
                ) : null}
                {scene.on_screen_text.length ? (
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {scene.on_screen_text.map((text, textIndex) => (
                      <span
                        key={`${scene.index}-text-${textIndex}`}
                        className="rounded-lg border border-border/70 bg-card px-2 py-1 text-[11px] text-foreground/80"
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
