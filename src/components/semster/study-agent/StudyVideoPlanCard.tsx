import { useEffect, useMemo, useRef, useState } from "react";
import { AlertTriangle, CheckCircle2, Clock, Download, Film, ListChecks, Loader2, PlayCircle, RotateCcw, Square, XCircle } from "lucide-react";
import { cancelArtifactRender, downloadSlides, fetchArtifactMedia } from "@/lib/study-agent/api";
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
  const [stopped, setStopped] = useState(false);
  const rendering =
    !stopped && !isSample && !completed && !failed && (renderState === "queued" || renderState === "rendering");
  const videoMeta = artifact.metadata.video;

  const [slidesBusy, setSlidesBusy] = useState<string | null>(null);
  const [slidesError, setSlidesError] = useState<string | null>(null);
  const [mediaUrl, setMediaUrl] = useState<string | null>(null);
  const [mediaLoading, setMediaLoading] = useState(false);
  const [mediaError, setMediaError] = useState<string | null>(null);
  // Interactive checkpoints: pause at metadata time, overlay question.
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const checkpoints = useMemo(
    () =>
      (artifact.metadata.checkpoints ?? []).filter(
        (cp) => typeof cp.time === "number" && cp.options?.length,
      ),
    [artifact.metadata.checkpoints],
  );
  const chapters = artifact.metadata.chapters ?? [];
  const isArabic = artifact.metadata.language === "ar";
  const [activeCheckpoint, setActiveCheckpoint] = useState<number | null>(null);
  const [answered, setAnswered] = useState<Record<number, number>>({});
  const [dismissed, setDismissed] = useState<Record<number, boolean>>({});
  const [currentTime, setCurrentTime] = useState(0);

  function handleTimeUpdate() {
    const video = videoRef.current;
    if (!video) return;
    setCurrentTime(video.currentTime);
    if (activeCheckpoint !== null) return;
    const due = checkpoints.findIndex(
      (cp, i) =>
        !dismissed[i] &&
        answered[i] === undefined &&
        video.currentTime >= (cp.time ?? Infinity) &&
        video.currentTime < (cp.pause_end ?? cp.end),
    );
    if (due >= 0) {
      video.pause();
      setActiveCheckpoint(due);
    }
  }

  function answerCheckpoint(optionIndex: number) {
    if (activeCheckpoint === null) return;
    setAnswered((prev) => ({ ...prev, [activeCheckpoint]: optionIndex }));
  }

  function continueVideo() {
    if (activeCheckpoint !== null) {
      setDismissed((prev) => ({ ...prev, [activeCheckpoint]: true }));
    }
    setActiveCheckpoint(null);
    void videoRef.current?.play();
  }

  function seekTo(seconds: number) {
    const video = videoRef.current;
    if (!video) return;
    video.currentTime = Math.max(0, seconds);
    setActiveCheckpoint(null);
    void video.play();
  }

  function restartCheckpoints() {
    setAnswered({});
    setDismissed({});
    setActiveCheckpoint(null);
    seekTo(0);
  }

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
            <>
              <div className="h-1.5 overflow-hidden rounded-full bg-muted">
                <div
                  className="h-full rounded-full bg-brand transition-all"
                  style={{ width: `${renderProgress ?? 10}%` }}
                />
              </div>
              <button
                type="button"
                onClick={() => {
                  setStopped(true);
                  void cancelArtifactRender(artifact.id).catch(() => undefined);
                }}
                className="inline-flex items-center gap-1.5 rounded-full border border-border/70 bg-background/70 px-3 py-1.5 text-xs font-semibold text-foreground/85 transition hover:bg-destructive hover:text-destructive-foreground"
              >
                <Square className="h-3 w-3 fill-current" /> Stop rendering
              </button>
            </>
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
              <div className="relative overflow-hidden rounded-xl border border-border/70 bg-black">
                <video
                  ref={videoRef}
                  controls={activeCheckpoint === null}
                  preload="metadata"
                  src={mediaUrl}
                  onTimeUpdate={handleTimeUpdate}
                  className="aspect-video w-full"
                />
                {activeCheckpoint !== null && checkpoints[activeCheckpoint] ? (
                  <div
                    dir={isArabic ? "rtl" : "ltr"}
                    className="absolute inset-0 flex items-center justify-center bg-black/70 p-4 backdrop-blur-[2px]"
                  >
                    <div className="w-full max-w-lg rounded-2xl bg-card p-5 shadow-2xl">
                      <p className="text-xs font-bold uppercase tracking-wider text-primary">
                        {isArabic ? "نقطة تحقق — اختر الإجابة" : "Checkpoint — your turn"}
                      </p>
                      <p className="mt-2 text-base font-bold leading-7">
                        {checkpoints[activeCheckpoint].question}
                      </p>
                      <div className="mt-4 space-y-2">
                        {checkpoints[activeCheckpoint].options.map((option, optionIndex) => {
                          const chosen = answered[activeCheckpoint];
                          const correctIndex = checkpoints[activeCheckpoint].answer_index;
                          const isCorrect = correctIndex === optionIndex;
                          const isChosen = chosen === optionIndex;
                          return (
                            <button
                              key={optionIndex}
                              type="button"
                              disabled={chosen !== undefined}
                              onClick={() => answerCheckpoint(optionIndex)}
                              className={`flex w-full items-center gap-3 rounded-xl border px-4 py-3 text-start text-sm font-semibold transition ${
                                chosen === undefined
                                  ? "border-border bg-background hover:border-primary hover:bg-accent"
                                  : isCorrect
                                    ? "border-success bg-success-soft text-success"
                                    : isChosen
                                      ? "border-destructive bg-destructive/10 text-destructive"
                                      : "border-border bg-background opacity-60"
                              }`}
                            >
                              <span className="grid h-7 w-7 shrink-0 place-items-center rounded-full bg-accent text-xs font-bold text-accent-foreground">
                                {"ABCD"[optionIndex]}
                              </span>
                              <span className="flex-1">{option}</span>
                              {chosen !== undefined && isCorrect ? (
                                <CheckCircle2 className="h-5 w-5 shrink-0" />
                              ) : chosen !== undefined && isChosen ? (
                                <XCircle className="h-5 w-5 shrink-0" />
                              ) : null}
                            </button>
                          );
                        })}
                      </div>
                      {answered[activeCheckpoint] !== undefined ? (
                        <div className="mt-4 space-y-3">
                          <p className="text-sm font-semibold">
                            {answered[activeCheckpoint] ===
                            checkpoints[activeCheckpoint].answer_index
                              ? isArabic
                                ? "إجابة صحيحة! أحسنت 🎉"
                                : "Correct! Well done 🎉"
                              : isArabic
                                ? "مش بالظبط — بص على الإجابة الصحيحة فوق."
                                : "Not quite — the correct answer is highlighted above."}
                          </p>
                          {checkpoints[activeCheckpoint].explanation ? (
                            <p className="rounded-lg bg-muted/60 px-3 py-2 text-sm leading-6">
                              {checkpoints[activeCheckpoint].explanation}
                            </p>
                          ) : null}
                          <button
                            type="button"
                            onClick={continueVideo}
                            className="inline-flex h-10 items-center gap-2 rounded-xl bg-brand px-5 text-sm font-bold text-navy shadow-soft transition hover:brightness-110"
                          >
                            <PlayCircle className="h-4 w-4" />
                            {isArabic ? "كمّل الفيديو" : "Continue video"}
                          </button>
                        </div>
                      ) : null}
                    </div>
                  </div>
                ) : null}
              </div>
              {chapters.length ? (
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="text-xs font-semibold text-muted-foreground">
                    {isArabic ? "الفصول:" : "Chapters:"}
                  </span>
                  {chapters.map((chapter, chapterIndex) => (
                    <button
                      key={`${chapter.start}-${chapterIndex}`}
                      type="button"
                      onClick={() => seekTo(chapter.start)}
                      className={`inline-flex h-7 items-center gap-1 rounded-full border px-2.5 text-[11px] font-semibold transition hover:bg-accent ${
                        currentTime >= chapter.start && currentTime < chapter.end
                          ? "border-primary bg-accent text-accent-foreground"
                          : "border-border/70 bg-card"
                      }`}
                    >
                      {formatTime(chapter.start)} · {chapter.title}
                    </button>
                  ))}
                  {checkpoints.length ? (
                    <button
                      type="button"
                      onClick={restartCheckpoints}
                      className="inline-flex h-7 items-center gap-1 rounded-full border border-border/70 bg-card px-2.5 text-[11px] font-semibold transition hover:bg-accent"
                    >
                      <RotateCcw className="h-3 w-3" />
                      {isArabic ? "إعادة الأسئلة" : "Replay checkpoints"}
                    </button>
                  ) : null}
                </div>
              ) : null}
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
                  <button
                    type="button"
                    disabled={!completed}
                    onClick={() => seekTo(scene.start_seconds)}
                    title={completed ? "Play from here" : undefined}
                    className="inline-flex items-center gap-1 rounded-full bg-muted px-2 py-0.5 font-mono text-[11px] text-muted-foreground transition enabled:hover:bg-accent enabled:hover:text-accent-foreground"
                  >
                    <PlayCircle className="h-3 w-3" />
                    {formatTime(scene.start_seconds)} - {formatTime(scene.end_seconds)}
                  </button>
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
