"""Render study video lesson plans into real, playable MP4 artifacts.

The pipeline is intentionally local and deterministic: one slide frame per
scene is drawn with Pillow, narration is synthesized with edge-tts when the
network service is reachable, and imageio-ffmpeg encodes H.264/AAC segments
that are concatenated into a single MP4. The job and artifact are only marked
completed after the output file exists, decodes cleanly with ffmpeg and has a
positive duration. Failures bubble up with a concise reason; callers persist
them. If narration synthesis fails the render falls back to silent audio and
records that honestly in the artifact metadata.
"""

from __future__ import annotations

import asyncio
import hashlib
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from . import store
from .config import STUDY_ARTIFACTS_DIR, redact

WIDTH = 1280
HEIGHT = 720
FPS = 24
MAX_SCENES = 20
TTS_TIMEOUT_SECONDS = 60


class VideoRenderError(RuntimeError):
    """Raised when a lesson cannot be rendered to a valid MP4."""


def owner_hash(owner_id: str) -> str:
    return hashlib.sha256(owner_id.encode("utf-8")).hexdigest()[:16]


def _ffmpeg_exe() -> str:
    try:
        import imageio_ffmpeg

        executable = imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as exc:  # pragma: no cover - depends on installed wheel
        raise VideoRenderError(f"The MP4 encoder is unavailable: {redact(str(exc))}") from exc
    if not executable or not Path(executable).is_file():
        raise VideoRenderError("The MP4 encoder binary could not be found.")
    return str(executable)


def render_available() -> tuple[bool, str | None]:
    """Whether the local rendering stack is installed and usable."""

    try:
        import PIL  # noqa: F401
        import edge_tts  # noqa: F401
    except Exception as exc:
        return False, f"Rendering dependency missing: {redact(str(exc))}"
    try:
        _ffmpeg_exe()
    except VideoRenderError as exc:
        return False, str(exc)
    return True, None


# ---------------------------------------------------------------------------
# Slide artwork
# ---------------------------------------------------------------------------

_BOLD_FONTS = (
    "C:/Windows/Fonts/segoeuib.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
)
_REGULAR_FONTS = (
    "C:/Windows/Fonts/segoeui.ttf",
    "C:/Windows/Fonts/arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
)


def _font(size: int, *, bold: bool = False):
    from PIL import ImageFont

    for candidate in _BOLD_FONTS if bold else _REGULAR_FONTS:
        try:
            if Path(candidate).is_file():
                return ImageFont.truetype(candidate, size)
        except Exception:
            continue
    return ImageFont.load_default()


def _wrap_text(draw, text: str, font, max_width: int) -> list[str]:
    words = str(text).split()
    if not words:
        return []
    lines: list[str] = []
    current = ""
    for word in words:
        trial = f"{current} {word}".strip()
        try:
            width = draw.textlength(trial, font=font)
        except Exception:
            width = len(trial) * 9
        if width <= max_width or not current:
            current = trial
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def _trim_to_lines(draw, text: str, font, max_width: int, max_lines: int) -> tuple[list[str], bool]:
    lines = _wrap_text(draw, text, font, max_width)
    if len(lines) <= max_lines:
        return lines, False
    kept = lines[:max_lines]
    last = kept[-1]
    while last and draw.textlength(f"{last}…", font=font) > max_width:
        last = last[:-1]
    kept[-1] = f"{last.rstrip()}…"
    return kept, True


def render_slide(
    scene: dict[str, Any],
    index: int,
    total: int,
    lesson_title: str,
    out_path: Path,
) -> None:
    from PIL import Image, ImageDraw

    image = Image.new("RGB", (WIDTH, HEIGHT), (247, 249, 253))
    draw = ImageDraw.Draw(image)

    navy = (24, 34, 74)
    primary = (45, 92, 214)
    accent = (221, 231, 252)
    body_text = (30, 38, 62)
    muted = (96, 106, 130)
    white = (255, 255, 255)

    # Header band
    draw.rectangle([0, 0, WIDTH, 176], fill=navy)
    draw.rectangle([0, 176, WIDTH, 184], fill=primary)
    small_font = _font(20, bold=True)
    draw.text((64, 30), "SEMSTER STUDY ASSISTANT  ·  VIDEO LESSON", font=small_font, fill=(170, 188, 235))
    title_font = _font(40, bold=True)
    scene_title = str(scene.get("title") or f"Scene {index}").strip()
    title_lines, _ = _trim_to_lines(draw, scene_title, title_font, WIDTH - 128, 2)
    for line_index, line in enumerate(title_lines):
        draw.text((64, 70 + line_index * 48), line, font=title_font, fill=white)

    # Scene counter pill
    counter_font = _font(20, bold=True)
    counter = f"Scene {index} / {total}"
    try:
        counter_width = int(draw.textlength(counter, font=counter_font))
    except Exception:
        counter_width = 150
    draw.rounded_rectangle([WIDTH - 64 - counter_width - 32, 28, WIDTH - 64, 66], radius=19, fill=(44, 60, 116))
    draw.text((WIDTH - 64 - counter_width - 16, 34), counter, font=counter_font, fill=white)

    # Body bullets: prefer on-screen text, fall back to narration sentences.
    bullets = [str(item).strip() for item in (scene.get("on_screen_text") or []) if str(item).strip()]
    if not bullets:
        narration = str(scene.get("narration") or "").strip()
        sentences = [part.strip() for part in re.split(r"(?<=[.!?۔؟])\s+", narration) if part.strip()]
        bullets = sentences[:4] or ([narration] if narration else [])
    bullets = bullets[:5]

    body_font = _font(30)
    y = 224
    max_body_y = 632
    if bullets:
        for bullet in bullets:
            lines, _ = _trim_to_lines(draw, bullet, body_font, WIDTH - 240, 2)
            if not lines or y + len(lines) * 42 > max_body_y:
                break
            draw.rounded_rectangle([64, y + 10, 76, y + 22], radius=6, fill=primary)
            for line_index, line in enumerate(lines):
                draw.text((96, y + line_index * 42), line, font=body_font, fill=body_text)
            y += len(lines) * 42 + 26
    else:
        visual = str(scene.get("visual") or "").strip()
        if visual:
            lines, _ = _trim_to_lines(draw, visual, body_font, WIDTH - 160, 4)
            for line_index, line in enumerate(lines):
                draw.text((64, 230 + line_index * 44), line, font=body_font, fill=body_text)

    # Decorative panel if space remains
    if y < 520:
        draw.rounded_rectangle([64, 552, WIDTH - 64, 620], radius=18, fill=accent)
        hint_font = _font(20)
        hint, _ = _trim_to_lines(draw, str(scene.get("visual") or "Review this scene with your study material."), hint_font, WIDTH - 170, 2)
        if hint:
            draw.text((90, 570), hint[0], font=hint_font, fill=(45, 62, 112))

    # Footer
    draw.line([64, 652, WIDTH - 64, 652], fill=(214, 221, 236), width=2)
    footer_font = _font(18)
    lesson_label, _ = _trim_to_lines(draw, lesson_title, footer_font, 760, 1)
    draw.text((64, 666), lesson_label[0] if lesson_label else "", font=footer_font, fill=muted)
    right_label = "Generated from your study material"
    try:
        right_width = int(draw.textlength(right_label, font=footer_font))
    except Exception:
        right_width = 260
    draw.text((WIDTH - 64 - right_width, 666), right_label, font=footer_font, fill=muted)

    image.save(out_path, format="PNG")


# ---------------------------------------------------------------------------
# Narration
# ---------------------------------------------------------------------------

def _voice_for(text: str) -> str:
    letters = [char for char in text if char.isalpha()]
    arabic = sum(1 for char in letters if "\u0600" <= char <= "\u06ff")
    if letters and arabic / len(letters) > 0.35:
        return "ar-EG-SalmaNeural"
    return "en-US-AriaNeural"


def synthesize_narration(text: str, out_path: Path) -> bool:
    """Synthesize narration audio; returns False when the TTS service fails."""

    cleaned = " ".join(str(text).split())[:4000]
    if not cleaned:
        return False
    try:
        import edge_tts
    except Exception:
        return False

    async def _run() -> None:
        communicate = edge_tts.Communicate(cleaned, _voice_for(cleaned))
        await asyncio.wait_for(communicate.save(str(out_path)), timeout=TTS_TIMEOUT_SECONDS)

    try:
        asyncio.run(_run())
    except Exception:
        try:
            out_path.unlink(missing_ok=True)
        except OSError:
            pass
        return False
    return out_path.is_file() and out_path.stat().st_size > 1024


# ---------------------------------------------------------------------------
# Encoding
# ---------------------------------------------------------------------------

def _run_ffmpeg(args: list[str], timeout: float = 240.0) -> subprocess.CompletedProcess[str]:
    command = [_ffmpeg_exe(), "-hide_banner", "-loglevel", "error", *args]
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        return subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=timeout,
            creationflags=creationflags,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise VideoRenderError("Encoding the lesson video timed out.") from exc
    except OSError as exc:
        raise VideoRenderError(f"Could not start the video encoder: {redact(str(exc))}") from exc


def _encode_segment(
    image_path: Path,
    audio_path: Path | None,
    out_path: Path,
    *,
    duration_seconds: float,
) -> None:
    duration = max(1.0, duration_seconds)
    if audio_path is not None:
        result = _run_ffmpeg(
            [
                "-y",
                "-loop",
                "1",
                "-framerate",
                str(FPS),
                "-i",
                str(image_path),
                "-i",
                str(audio_path),
                "-af",
                f"apad=whole_dur={duration:.3f},atrim=duration={duration:.3f}",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-tune",
                "stillimage",
                "-pix_fmt",
                "yuv420p",
                "-r",
                str(FPS),
                "-c:a",
                "aac",
                "-b:a",
                "128k",
                "-ar",
                "44100",
                "-t",
                f"{duration:.3f}",
                "-shortest",
                "-movflags",
                "+faststart",
                str(out_path),
            ]
        )
    else:
        result = _run_ffmpeg(
            [
                "-y",
                "-loop",
                "1",
                "-framerate",
                str(FPS),
                "-i",
                str(image_path),
                "-f",
                "lavfi",
                "-i",
                "anullsrc=channel_layout=stereo:sample_rate=44100",
                "-t",
                f"{duration:.3f}",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-tune",
                "stillimage",
                "-pix_fmt",
                "yuv420p",
                "-r",
                str(FPS),
                "-c:a",
                "aac",
                "-b:a",
                "128k",
                "-shortest",
                "-movflags",
                "+faststart",
                str(out_path),
            ]
        )
    if result.returncode != 0 or not out_path.is_file() or out_path.stat().st_size < 1024:
        detail = redact((result.stderr or result.stdout or "unknown encoder error").strip()[-300:])
        raise VideoRenderError(f"The video encoder could not render a scene: {detail}")


def _concat_segments(segment_paths: list[Path], out_path: Path, work_dir: Path) -> None:
    listing = work_dir / "segments.txt"
    lines = []
    for path in segment_paths:
        escaped = path.as_posix().replace("'", "'\\''")
        lines.append(f"file '{escaped}'")
    listing.write_text("\n".join(lines) + "\n", encoding="utf-8")
    result = _run_ffmpeg(
        [
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(listing),
            "-c",
            "copy",
            "-movflags",
            "+faststart",
            str(out_path),
        ]
    )
    if result.returncode != 0 or not out_path.is_file():
        detail = redact((result.stderr or result.stdout or "unknown concat error").strip()[-300:])
        raise VideoRenderError(f"The video encoder could not join the scenes: {detail}")


def probe_video(path: Path, expected_duration: float | None = None) -> float:
    """Validate that the MP4 decodes cleanly; returns duration in seconds."""

    command = [_ffmpeg_exe(), "-hide_banner", "-i", str(path), "-f", "null", "-"]
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=120,
            creationflags=creationflags,
            check=False,
        )
    except (subprocess.TimeoutExpired, OSError) as exc:
        raise VideoRenderError(f"The rendered video could not be validated: {redact(str(exc))}") from exc
    if result.returncode != 0:
        detail = redact((result.stderr or result.stdout or "unreadable file").strip()[-300:])
        raise VideoRenderError(f"The rendered video could not be validated: {detail}")
    match = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", result.stderr or "")
    if not match:
        raise VideoRenderError("The rendered video has no readable duration.")
    duration = int(match.group(1)) * 3600 + int(match.group(2)) * 60 + float(match.group(3))
    if duration < 0.5 or path.stat().st_size < 2048:
        raise VideoRenderError("The rendered video is empty or too short to play.")
    if expected_duration is not None and abs(duration - expected_duration) > 1.0:
        raise VideoRenderError(
            f"The rendered video duration was {duration:.2f}s instead of the planned "
            f"{expected_duration:.2f}s."
        )
    return round(duration, 2)


def _scenes(metadata: dict[str, Any]) -> list[dict[str, Any]]:
    raw_scenes = metadata.get("scenes")
    if not isinstance(raw_scenes, list):
        return []
    scenes: list[dict[str, Any]] = []
    for raw in raw_scenes[:MAX_SCENES]:
        if not isinstance(raw, dict):
            continue
        title = str(raw.get("title") or "").strip()
        narration = str(raw.get("narration") or "").strip()
        on_screen = raw.get("on_screen_text")
        on_screen_list = (
            [str(item).strip() for item in on_screen if str(item).strip()]
            if isinstance(on_screen, list)
            else []
        )
        if not (title or narration or on_screen_list):
            continue
        scenes.append(
            {
                "index": len(scenes) + 1,
                "title": title or f"Scene {len(scenes) + 1}",
                "narration": narration,
                "on_screen_text": on_screen_list,
                "visual": str(raw.get("visual") or "").strip(),
                "start_seconds": raw.get("start_seconds"),
                "end_seconds": raw.get("end_seconds"),
            }
        )
    return scenes


def _planned_duration_seconds(metadata: dict[str, Any]) -> float:
    try:
        duration_minutes = float(metadata.get("duration_minutes") or 7)
    except (TypeError, ValueError):
        duration_minutes = 7.0
    return max(60.0, duration_minutes * 60.0)


def normalize_scene_timeline(
    scenes: list[dict[str, Any]],
    planned_duration_seconds: float,
) -> list[dict[str, Any]]:
    """Return a contiguous timeline, repairing incomplete model-provided timings."""

    if not scenes:
        return []
    planned = max(1.0, float(planned_duration_seconds))
    starts: list[float] = []
    ends: list[float] = []
    for scene in scenes:
        try:
            starts.append(float(scene.get("start_seconds") or 0))
            ends.append(float(scene.get("end_seconds") or 0))
        except (TypeError, ValueError):
            starts.append(0.0)
            ends.append(0.0)

    valid = abs(starts[0]) < 0.01 and abs(ends[-1] - planned) < 0.01
    if valid:
        for index, (start, end) in enumerate(zip(starts, ends)):
            if end <= start:
                valid = False
                break
            if index and abs(start - ends[index - 1]) > 0.01:
                valid = False
                break

    if not valid:
        step = planned / len(scenes)
        starts = [index * step for index in range(len(scenes))]
        ends = [(index + 1) * step for index in range(len(scenes))]

    normalized: list[dict[str, Any]] = []
    for scene, start, end in zip(scenes, starts, ends):
        item = dict(scene)
        item["start_seconds"] = round(start, 3)
        item["end_seconds"] = round(end, 3)
        item["duration_seconds"] = round(end - start, 3)
        normalized.append(item)
    return normalized


def _safe_slug(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9-_]+", "-", value).strip("-")
    return cleaned[:40] or "lesson"


def _update_progress(
    owner_id: str,
    job_id: str,
    artifact_id: str | None,
    progress: int,
    *,
    render_state: str | None = None,
    note: str | None = None,
) -> None:
    store.update_job(owner_id, job_id, "RENDERING", progress=progress)
    if artifact_id:
        artifact = store.get_artifact(owner_id, artifact_id)
        if artifact:
            metadata = dict(artifact.get("metadata") or {})
            metadata["render_state"] = render_state or "rendering"
            metadata["render_progress"] = progress
            if note is not None:
                metadata["note"] = note
            store.update_artifact(owner_id, artifact_id, status="RENDERING", metadata=metadata)


def process_job(owner_id: str, job_id: str, artifact_id: str | None) -> None:
    """Render a queued video job. Exceptions mark the job failed in the worker."""

    job = store.get_job(owner_id, job_id)
    if job is None or job["status"] in {"COMPLETED", "FAILED", "CANCELLED"}:
        return
    target_artifact_id = artifact_id or job.get("artifact_id")
    if not target_artifact_id:
        raise VideoRenderError("The video job has no artifact to render.")
    artifact = store.get_artifact(owner_id, str(target_artifact_id))
    if artifact is None:
        raise VideoRenderError("The lesson plan artifact no longer exists.")
    metadata = dict(artifact.get("metadata") or {})
    scenes = normalize_scene_timeline(
        _scenes(metadata),
        _planned_duration_seconds(metadata),
    )
    if not scenes:
        raise VideoRenderError("The lesson plan has no scenes to render.")
    lesson_title = str(metadata.get("title") or artifact.get("title") or "Study lesson").strip()

    _update_progress(
        owner_id,
        job_id,
        str(target_artifact_id),
        20,
        render_state="rendering",
        note="Rendering the lesson video. Slide artwork, narration and MP4 encoding are in progress.",
    )

    output_dir = STUDY_ARTIFACTS_DIR / owner_hash(owner_id) / str(target_artifact_id)
    output_dir.mkdir(parents=True, exist_ok=True)
    relative_key = f"{owner_hash(owner_id)}/{target_artifact_id}/{_safe_slug(artifact.get('title') or 'lesson')}.mp4"
    final_path = STUDY_ARTIFACTS_DIR / relative_key

    narrated_scenes = 0
    failed_tts_scenes = 0
    scene_results: list[dict[str, Any]] = []

    with tempfile.TemporaryDirectory(prefix="semster_video_") as tmp:
        work_dir = Path(tmp)
        segment_paths: list[Path] = []
        total = len(scenes)
        for position, scene in enumerate(scenes, start=1):
            current = store.get_job(owner_id, job_id)
            if current is None or current["status"] == "CANCELLED":
                return
            frame_path = work_dir / f"scene_{position:02d}.png"
            render_slide(scene, position, total, lesson_title, frame_path)
            narration_text = " ".join(
                part
                for part in (
                    str(scene.get("narration") or "").strip(),
                    " ".join(scene.get("on_screen_text") or []).strip(),
                )
                if part
            ).strip() or str(scene.get("title") or "")
            audio_path: Path | None = None
            if scene.get("narration"):
                candidate = work_dir / f"scene_{position:02d}.mp3"
                if synthesize_narration(str(scene["narration"]), candidate):
                    audio_path = candidate
                    narrated_scenes += 1
                else:
                    failed_tts_scenes += 1
            segment_path = work_dir / f"scene_{position:02d}.mp4"
            _encode_segment(
                frame_path,
                audio_path,
                segment_path,
                duration_seconds=float(scene["duration_seconds"]),
            )
            segment_paths.append(segment_path)
            scene_results.append(
                {
                    "index": position,
                    "title": scene.get("title"),
                    "narrated": audio_path is not None,
                }
            )
            _update_progress(
                owner_id,
                job_id,
                str(target_artifact_id),
                30 + int(55 * position / total),
                render_state="rendering",
                note=f"Rendered scene {position} of {total}.",
            )

        if not segment_paths:
            raise VideoRenderError("No scenes could be rendered.")
        combined = work_dir / "lesson.mp4"
        _concat_segments(segment_paths, combined, work_dir)
        duration_seconds = probe_video(
            combined,
            expected_duration=_planned_duration_seconds(metadata),
        )
        staged = output_dir / ".lesson.mp4.tmp"
        staged.write_bytes(combined.read_bytes())
        staged.replace(final_path)
        size_bytes = final_path.stat().st_size
        if size_bytes < 2048:
            final_path.unlink(missing_ok=True)
            raise VideoRenderError("The rendered video file is unexpectedly small.")

    if failed_tts_scenes == 0 and narrated_scenes == total:
        audio_mode = "narrated"
        note = "Video rendered with slide visuals and synthesized narration."
    elif narrated_scenes > 0:
        audio_mode = "partial_narration"
        note = (
            f"Video rendered with slide visuals; narration was synthesized for {narrated_scenes} "
            f"of {total} scenes and {failed_tts_scenes} scenes use silent audio because the narration service failed."
        )
    else:
        audio_mode = "silent"
        note = (
            "Video rendered with slide visuals and silent audio because the narration service was unavailable."
        )

    current = store.get_job(owner_id, job_id)
    if current is None or current["status"] == "CANCELLED":
        final_path.unlink(missing_ok=True)
        return
    final_metadata = dict(metadata)
    final_metadata.update(
        {
            "status": "COMPLETED",
            "render_state": "completed",
            "render_progress": 100,
            "render_error": None,
            "note": note,
            "audio_mode": audio_mode,
            "scenes_rendered": len(scene_results),
            "planned_duration_seconds": _planned_duration_seconds(metadata),
            "scenes": scenes,
            "video": {
                "mime_type": "video/mp4",
                "size_bytes": size_bytes,
                "duration_seconds": duration_seconds,
                "width": WIDTH,
                "height": HEIGHT,
                "fps": FPS,
                "codec": "h264/aac",
                "audio_mode": audio_mode,
            },
            "rendered_at": store.now_iso(),
        }
    )
    updated = store.update_artifact(
        owner_id,
        str(target_artifact_id),
        status="COMPLETED",
        metadata=final_metadata,
        storage_key=relative_key,
    )
    if updated is None:
        final_path.unlink(missing_ok=True)
        raise VideoRenderError("The lesson artifact could not be updated after rendering.")
    store.update_job(owner_id, job_id, "COMPLETED", progress=100, error=None)
