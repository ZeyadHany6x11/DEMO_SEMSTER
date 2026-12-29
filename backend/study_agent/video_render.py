"""Render study video lesson plans into real, playable MP4 artifacts.

Audio-first pipeline: narration is synthesized first (edge-tts, one voice per
lesson, sentence chunks with word-boundary timings, cached and retried), the
actual audio duration is probed, and only then is the visual timeline built —
so speech is never trimmed to fit a predetermined scene length. Each scene is
a sequence of timed visual states (item reveal + highlight synced to the
narration, burned-in captions, checkpoint question/pause/answer phases)
rendered with Pillow and joined with real ffmpeg crossfade transitions at
30 FPS CFR. The requested duration is a planning budget for the script, not a
hard cut. A WebVTT caption sidecar, embedded subtitle stream and chapter
markers are produced alongside the MP4. Failures bubble up with a concise
reason; if narration synthesis fails a scene falls back to timed silent audio
and that is recorded honestly in the artifact metadata.
"""

from __future__ import annotations

import asyncio
import contextvars
import hashlib
import json
import math
import re
import subprocess
import tempfile
import uuid
from pathlib import Path
from typing import Any

from . import store
from .config import STUDY_ARTIFACTS_DIR, redact

WIDTH = 1280
HEIGHT = 720
FPS = 30
MAX_SCENES = 20
TTS_TIMEOUT_SECONDS = 60
MIN_DURATION_MINUTES = 1
MAX_DURATION_MINUTES = 15
INTRO_PAD_SECONDS = 0.45
OUTRO_PAD_SECONDS = 0.65
TRANSITION_SECONDS = 0.4
SENTENCE_PAUSE_SECONDS = 0.28
DEFAULT_CHECKPOINT_PAUSE_SECONDS = 4.0
TTS_RATE = "-5%"
TTS_CONCURRENCY = 3

# One voice per lesson, chosen by the lesson's dominant language. The second
# entry is a same-language fallback used only if the primary voice fails.
VOICES = {
    "ar": ("ar-EG-SalmaNeural", "ar-EG-ShakirNeural"),
    "en": ("en-US-AriaNeural", "en-US-JennyNeural"),
}

_ARABIC_RE = re.compile(r"[\u0600-\u06ff\u0750-\u077f]")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?؟۔…])\s+|\n{2,}")


class VideoRenderError(RuntimeError):
    """Raised when a lesson cannot be rendered to a valid MP4."""


def owner_hash(owner_id: str) -> str:
    return hashlib.sha256(owner_id.encode("utf-8")).hexdigest()[:16]


def clamp_duration_minutes(value: Any, default: int = 7) -> int:
    """Clamp a requested/model duration to the supported lesson range."""

    try:
        minutes = int(round(float(value)))
    except (TypeError, ValueError):
        minutes = default
    return max(MIN_DURATION_MINUTES, min(MAX_DURATION_MINUTES, minutes))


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
# Language, spoken text, sentences
# ---------------------------------------------------------------------------

def arabic_ratio(text: str) -> float:
    letters = [char for char in str(text) if char.isalpha()]
    if not letters:
        return 0.0
    return sum(1 for char in letters if _ARABIC_RE.match(char)) / len(letters)


def detect_language(texts: Any) -> str:
    """Dominant lesson language: 'ar' or 'en'."""

    if isinstance(texts, str):
        joined = texts
    else:
        joined = " ".join(str(item) for item in texts or [])
    return "ar" if arabic_ratio(joined) > 0.25 else "en"


def voice_for_language(language: str) -> str:
    return VOICES.get(language, VOICES["en"])[0]


def _voice_for(text: str) -> str:  # backwards-compatible helper
    return voice_for_language(detect_language(text))


_SPOKEN_REPLACEMENTS_EN = (
    (r"\be\.g\.", "for example"),
    (r"\bi\.e\.", "that is"),
    (r"\betc\.", "and so on"),
    (r"\bvs\.?", "versus"),
    (r"\bapprox\.?", "approximately"),
    (r"\bfig\.?\s*(\d+)", r"figure \1"),
    (r"\beq\.?\s*(\d+)", r"equation \1"),
    (r"(\d+(?:\.\d+)?)\s*%", r"\1 percent"),
    (r"\s*&\s*", " and "),
    (r"\s*\+\s*", " plus "),
    (r"\s*=\s*", " equals "),
    (r"\s*(?:->|→|⟶)\s*", ", then "),
    (r"\s*×\s*", " times "),
    (r"\s*÷\s*", " divided by "),
    (r"\s*<\s*", " less than "),
    (r"\s*>\s*", " greater than "),
    (r"\b(\d+)st\b", r"\1st"),
)


def clean_spoken_text(text: Any, language: str | None = None) -> str:
    """Turn written lesson text into text a TTS voice can say naturally.

    Strips Markdown, links, citations and code fences; expands common
    abbreviations and symbols; keeps sentence punctuation for natural pauses.
    """

    cleaned = str(text or "")
    cleaned = re.sub(r"```.*?```", " ", cleaned, flags=re.S)
    cleaned = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", cleaned)
    cleaned = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", cleaned)
    cleaned = re.sub(r"https?://\S+|www\.\S+", " ", cleaned)
    cleaned = re.sub(r"\[\d+(?:\s*,\s*\d+)*\]", " ", cleaned)  # citations
    cleaned = re.sub(r"<[^>]+>", " ", cleaned)
    cleaned = re.sub(r"(?m)^\s{0,3}#{1,6}\s*", "", cleaned)
    cleaned = re.sub(r"(?m)^\s*(?:[-*•]|\d+[.)])\s+", "", cleaned)
    cleaned = cleaned.replace("`", "").replace("*", "").replace("_", " ")
    cleaned = re.sub(r"[\U0001F000-\U0001FAFF☀-➿]", " ", cleaned)
    lang = language or detect_language(cleaned)
    if lang == "en":
        for pattern, replacement in _SPOKEN_REPLACEMENTS_EN:
            cleaned = re.sub(pattern, replacement, cleaned, flags=re.I)
    else:
        cleaned = cleaned.replace("٪", " بالمئة ").replace("&", " و ")
        cleaned = re.sub(r"\s*(?:->|→)\s*", "، ثم ", cleaned)
    cleaned = re.sub(r"\s+([,.!?؟،؛:])", r"\1", cleaned)
    cleaned = re.sub(r"([.!?؟])\1+", r"\1", cleaned)
    cleaned = " ".join(cleaned.split())
    return cleaned.strip(" -–—")


def split_sentences(text: str) -> list[str]:
    parts = [part.strip() for part in _SENTENCE_SPLIT_RE.split(str(text or "")) if part.strip()]
    return parts or ([str(text).strip()] if str(text).strip() else [])


def chunk_sentences(sentences: list[str], max_chars: int = 380) -> list[list[str]]:
    """Group sentences into TTS-sized chunks without dropping any text."""

    chunks: list[list[str]] = []
    current: list[str] = []
    length = 0
    for sentence in sentences:
        # A single very long sentence is split at clause boundaries.
        pieces = [sentence]
        while len(pieces[-1]) > max_chars:
            head = pieces[-1][:max_chars]
            cut = max(head.rfind(", "), head.rfind("، "), head.rfind("; "), head.rfind(" "))
            if cut < max_chars // 3:
                cut = max_chars
            pieces[-1:] = [pieces[-1][:cut].strip(), pieces[-1][cut:].strip()]
        for piece in pieces:
            if current and length + len(piece) + 1 > max_chars:
                chunks.append(current)
                current, length = [], 0
            current.append(piece)
            length += len(piece) + 1
    if current:
        chunks.append(current)
    return chunks


def estimate_speech_seconds(text: str, language: str) -> float:
    words = max(1, len(str(text).split()))
    words_per_second = 2.0 if language == "ar" else 2.35
    return max(2.5, words / words_per_second)


# ---------------------------------------------------------------------------
# Narration synthesis (edge-tts, word boundaries, cache, retry, fallback)
# ---------------------------------------------------------------------------

def _tts_cache_dir() -> Path:
    path = STUDY_ARTIFACTS_DIR / ".tts-cache"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _prune_tts_cache(max_files: int = 400) -> None:
    try:
        files = sorted(_tts_cache_dir().glob("*.mp3"), key=lambda item: item.stat().st_mtime)
    except OSError:
        return
    for stale in files[:-max_files] if len(files) > max_files else []:
        stale.unlink(missing_ok=True)
        stale.with_suffix(".json").unlink(missing_ok=True)


def _cache_key(text: str, voice: str, rate: str) -> str:
    return hashlib.sha256(f"{voice}\0{rate}\0{text}".encode("utf-8")).hexdigest()


async def _tts_once(text: str, voice: str, rate: str) -> tuple[bytes, list[dict[str, Any]]]:
    import edge_tts

    communicate = edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary")
    audio = bytearray()
    words: list[dict[str, Any]] = []

    async def _collect() -> None:
        async for chunk in communicate.stream():
            if chunk.get("type") == "audio":
                audio.extend(chunk.get("data") or b"")
            elif chunk.get("type") == "WordBoundary":
                words.append(
                    {
                        "text": str(chunk.get("text") or ""),
                        "start": float(chunk.get("offset") or 0) / 10_000_000,
                        "duration": float(chunk.get("duration") or 0) / 10_000_000,
                    }
                )

    await asyncio.wait_for(_collect(), timeout=TTS_TIMEOUT_SECONDS)
    if len(audio) < 1024:
        raise VideoRenderError("Narration synthesis returned no audio.")
    return bytes(audio), words


async def _tts_chunk_cached(
    text: str, voice: str, fallback_voice: str, rate: str, semaphore: asyncio.Semaphore
) -> dict[str, Any]:
    """Synthesize one chunk; returns audio path + word timings, or an error."""

    key = _cache_key(text, voice, rate)
    cache_dir = _tts_cache_dir()
    cached_audio = cache_dir / f"{key}.mp3"
    cached_meta = cache_dir / f"{key}.json"
    if cached_audio.is_file() and cached_audio.stat().st_size > 1024:
        words: list[dict[str, Any]] = []
        try:
            words = json.loads(cached_meta.read_text(encoding="utf-8")).get("words", [])
        except Exception:
            words = []
        return {"path": cached_audio, "words": words, "voice": voice, "cached": True}

    attempts = [(voice, 0.0), (voice, 0.6), (fallback_voice, 1.4)]
    last_error: Exception | None = None
    async with semaphore:
        for attempt_voice, delay in attempts:
            if delay:
                await asyncio.sleep(delay)
            try:
                audio, words = await _tts_once(text, attempt_voice, rate)
            except Exception as exc:  # network/service failure: retry/fallback
                last_error = exc
                continue
            tmp = cache_dir / f".{key}.{uuid.uuid4().hex}.tmp"
            tmp.write_bytes(audio)
            tmp.replace(cached_audio)
            try:
                cached_meta.write_text(json.dumps({"words": words}), encoding="utf-8")
            except OSError:
                pass
            return {"path": cached_audio, "words": words, "voice": attempt_voice, "cached": False}
    return {"path": None, "words": [], "voice": voice, "error": redact(str(last_error or "TTS failed"))}


def synthesize_narration(
    text: str,
    out_path: Path,
    voice: str | None = None,
    rate: str = TTS_RATE,
) -> bool:
    """Synthesize narration audio (all of it, chunked); False if TTS fails."""

    language = detect_language(text)
    cleaned = clean_spoken_text(text, language)
    if not cleaned:
        return False
    primary = voice or voice_for_language(language)
    fallback = VOICES.get(language, VOICES["en"])[1]
    if primary == fallback:
        fallback = VOICES.get(language, VOICES["en"])[0]
    chunks = [" ".join(group) for group in chunk_sentences(split_sentences(cleaned))]

    async def _run() -> list[dict[str, Any]]:
        semaphore = asyncio.Semaphore(TTS_CONCURRENCY)
        return await asyncio.gather(
            *(_tts_chunk_cached(chunk, primary, fallback, rate, semaphore) for chunk in chunks)
        )

    try:
        results = asyncio.run(_run())
    except Exception:
        return False
    if not results or any(result.get("path") is None for result in results):
        return False
    try:
        if out_path.suffix.lower() == ".mp3":
            with tempfile.TemporaryDirectory(prefix="semster_tts_") as tmp:
                wav_path = Path(tmp) / "narration.wav"
                _assemble_audio([Path(result["path"]) for result in results], wav_path, Path(tmp))
                encoded = _run_ffmpeg([
                    "-y", "-i", str(wav_path), "-c:a", "libmp3lame", "-b:a", "160k", str(out_path),
                ])
                if encoded.returncode != 0:
                    return False
        else:
            _assemble_audio([Path(result["path"]) for result in results], out_path)
    except Exception:
        return False
    return out_path.is_file() and out_path.stat().st_size > 1024


# ---------------------------------------------------------------------------
# ffmpeg helpers
# ---------------------------------------------------------------------------

def _run_ffmpeg(args: list[str], timeout: float = 300.0) -> subprocess.CompletedProcess[str]:
    command = [_ffmpeg_exe(), "-hide_banner", "-loglevel", "error", *args]
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        return subprocess.run(
            command, capture_output=True, text=True, timeout=timeout,
            creationflags=creationflags, check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise VideoRenderError("Encoding the lesson video timed out.") from exc
    except OSError as exc:
        raise VideoRenderError(f"Could not start the video encoder: {redact(str(exc))}") from exc


def _probe_duration(path: Path) -> float | None:
    try:
        result = subprocess.run(
            [_ffmpeg_exe(), "-hide_banner", "-i", str(path), "-f", "null", "-"],
            capture_output=True, text=True, timeout=120, check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (subprocess.TimeoutExpired, OSError):
        return None
    match = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", result.stderr or "")
    if not match:
        return None
    return int(match.group(1)) * 3600 + int(match.group(2)) * 60 + float(match.group(3))


def probe_video(path: Path, expected_duration: float | None = None) -> float:
    """Validate that the MP4 decodes cleanly; returns duration in seconds."""

    duration = _probe_duration(path)
    if duration is None:
        raise VideoRenderError("The rendered video has no readable duration.")
    if duration < 0.5 or path.stat().st_size < 2048:
        raise VideoRenderError("The rendered video is empty or too short to play.")
    if expected_duration is not None and abs(duration - expected_duration) > max(1.2, expected_duration * 0.01):
        raise VideoRenderError(
            f"The rendered video duration was {duration:.2f}s instead of the planned "
            f"{expected_duration:.2f}s."
        )
    return round(duration, 2)


def _silence_wav(path: Path, seconds: float) -> Path:
    result = _run_ffmpeg([
        "-y", "-f", "lavfi", "-i", "anullsrc=channel_layout=mono:sample_rate=48000",
        "-t", f"{max(0.05, seconds):.3f}", "-c:a", "pcm_s16le", str(path),
    ])
    if result.returncode != 0 or not path.is_file():
        raise VideoRenderError("Could not create narration pause audio.")
    return path


def _to_wav(source: Path, out_path: Path) -> Path:
    result = _run_ffmpeg([
        "-y", "-i", str(source), "-vn", "-ac", "1", "-ar", "48000",
        "-c:a", "pcm_s16le", str(out_path),
    ])
    if result.returncode != 0 or not out_path.is_file():
        raise VideoRenderError("Could not decode narration audio.")
    return out_path


def _assemble_audio(
    parts: list[Path | float],
    out_path: Path,
    work_dir: Path | None = None,
) -> Path:
    """Join audio files (Path) and silences (float seconds) into one WAV.

    Speech is never trimmed: the output is exactly the parts back to back.
    """

    work = work_dir or out_path.parent
    work.mkdir(parents=True, exist_ok=True)
    wavs: list[Path] = []
    for index, part in enumerate(parts):
        if isinstance(part, (int, float)):
            if part > 0.01:
                wavs.append(_silence_wav(work / f"{out_path.stem}_sil{index}.wav", float(part)))
        elif Path(part).suffix.lower() == ".wav":
            wavs.append(Path(part))
        else:
            wavs.append(_to_wav(Path(part), work / f"{out_path.stem}_part{index}.wav"))
    if not wavs:
        return _silence_wav(out_path, 0.1)
    if len(wavs) == 1 and wavs[0] != out_path:
        result = _run_ffmpeg(["-y", "-i", str(wavs[0]), "-c:a", "pcm_s16le", str(out_path)])
        if result.returncode != 0:
            raise VideoRenderError("Could not assemble narration audio.")
        return out_path
    listing = work / f"{out_path.stem}_concat.txt"
    listing.write_text(
        "".join(f"file '{path.as_posix().replace(chr(39), chr(39) + chr(92) + chr(39) + chr(39))}'\n" for path in wavs),
        encoding="utf-8",
    )
    result = _run_ffmpeg([
        "-y", "-f", "concat", "-safe", "0", "-i", str(listing),
        "-c:a", "pcm_s16le", str(out_path),
    ])
    if result.returncode != 0 or not out_path.is_file():
        detail = redact((result.stderr or "unknown error").strip()[-300:])
        raise VideoRenderError(f"Could not assemble narration audio: {detail}")
    return out_path


# ---------------------------------------------------------------------------
# Scene model: dynamic visual types, checkpoint, items
# ---------------------------------------------------------------------------

_VISUAL_KINDS = {"bullets", "steps", "flow", "equation", "code", "table", "summary", "checkpoint", "title"}
_PAGE_SIZES = {"bullets": 5, "steps": 5, "flow": 5, "summary": 6, "code": 10, "table": 6, "equation": 1, "checkpoint": 6, "title": 5}


def _as_text_list(value: Any, limit: int = 24) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()][:limit]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


def _visual_data(scene: dict[str, Any]) -> dict[str, Any]:
    visual = scene.get("visual")
    if isinstance(visual, dict):
        return visual
    data = scene.get("visual_data")
    return data if isinstance(data, dict) else {}


def scene_kind(scene: dict[str, Any]) -> str:
    if isinstance(scene.get("checkpoint"), dict) and scene["checkpoint"]:
        return "checkpoint"
    data = _visual_data(scene)
    for candidate in (scene.get("kind"), scene.get("type"), scene.get("visual_type"), data.get("type"), data.get("kind")):
        kind = str(candidate or "").strip().lower()
        if kind in _VISUAL_KINDS:
            return kind
    visual_text = str(scene.get("visual") or "")
    if "->" in visual_text or "→" in visual_text:
        return "flow"
    return "bullets"


def scene_items(scene: dict[str, Any]) -> list[str]:
    """On-screen items, from structured visual data first, then bullets."""

    kind = scene_kind(scene)
    data = _visual_data(scene)
    checkpoint = scene.get("checkpoint") if isinstance(scene.get("checkpoint"), dict) else {}
    if kind == "checkpoint":
        return _as_text_list(checkpoint.get("options"), 6)
    if kind == "equation":
        equation = str(data.get("equation") or scene.get("equation") or "").strip()
        if equation:
            return [equation]
    if kind == "code":
        code = str(data.get("code") or scene.get("code") or "")
        if code.strip():
            return [line.rstrip() for line in code.strip("\n").splitlines()][:24]
    if kind == "table":
        rows = data.get("rows") or scene.get("rows")
        if isinstance(rows, list) and rows:
            return [
                " | ".join(str(cell).strip() for cell in row) if isinstance(row, list) else str(row)
                for row in rows
            ][:12]
    for key in ("items", "steps", "points", "bullets"):
        items = _as_text_list(data.get(key))
        if items:
            return items
    items = _as_text_list(scene.get("on_screen_text")) or _as_text_list(scene.get("bullets"))
    if items:
        return items
    visual_text = str(scene.get("visual") or "").strip()
    if kind == "flow" and visual_text:
        return [part.strip() for part in re.split(r"->|→", visual_text) if part.strip()][:8]
    narration = str(scene.get("narration") or scene.get("spoken_text") or "").strip()
    return split_sentences(clean_spoken_text(narration))[:6]


def scene_spoken_parts(scene: dict[str, Any], language: str) -> list[tuple[str, float]]:
    """(spoken text, silence-after-seconds) parts; checkpoint adds a pause.

    Empty narration falls back to speaking the title and on-screen items, so
    a scene is never silently blank when TTS is available.
    """

    checkpoint = scene.get("checkpoint") if isinstance(scene.get("checkpoint"), dict) else {}
    if checkpoint:
        question = clean_spoken_text(
            checkpoint.get("question") or scene.get("narration") or scene.get("spoken_text") or scene.get("title"),
            language,
        )
        options = _as_text_list(checkpoint.get("options"), 6)
        if options:
            labels = "ABCD"
            spoken_options = ". ".join(
                f"{labels[i]}: {clean_spoken_text(option, language)}" for i, option in enumerate(options)
            )
            question = f"{question} {spoken_options}".strip()
        try:
            pause = float(checkpoint.get("pause_seconds") or DEFAULT_CHECKPOINT_PAUSE_SECONDS)
        except (TypeError, ValueError):
            pause = DEFAULT_CHECKPOINT_PAUSE_SECONDS
        pause = max(2.5, min(10.0, pause))
        answer = clean_spoken_text(checkpoint.get("answer") or "", language)
        explanation = clean_spoken_text(checkpoint.get("explanation") or "", language)
        if answer:
            prefix = "الإجابة الصحيحة هي" if language == "ar" else "The correct answer is"
            answer_text = f"{prefix}: {answer}."
            if explanation:
                answer_text = f"{answer_text} {explanation}"
        else:
            answer_text = explanation
        parts: list[tuple[str, float]] = [(question, pause)]
        if answer_text:
            parts.append((answer_text, 0.0))
        return [(text, silence) for text, silence in parts if text]

    narration = clean_spoken_text(scene.get("spoken_text") or scene.get("narration") or "", language)
    if narration:
        return [(narration, 0.0)]
    fallback_bits = [str(scene.get("title") or "").strip(), *scene_items(scene)[:5]]
    fallback = clean_spoken_text(". ".join(bit for bit in fallback_bits if bit), language)
    return [(fallback, 0.0)] if fallback else []


def _scenes(metadata: dict[str, Any]) -> list[dict[str, Any]]:
    raw_scenes = metadata.get("scenes")
    if not isinstance(raw_scenes, list):
        return []
    scenes: list[dict[str, Any]] = []
    for raw in raw_scenes[:MAX_SCENES]:
        if not isinstance(raw, dict):
            continue
        scene = dict(raw)
        scene["index"] = len(scenes) + 1
        scene["title"] = str(raw.get("title") or f"Scene {len(scenes) + 1}").strip()
        scene["narration"] = str(raw.get("spoken_text") or raw.get("narration") or "").strip()
        scene["on_screen_text"] = _as_text_list(raw.get("on_screen_text")) or _as_text_list(raw.get("bullets"))
        if not (scene["narration"] or scene["on_screen_text"] or raw.get("checkpoint") or raw.get("visual")):
            continue
        scenes.append(scene)
    return scenes


def _planned_duration_seconds(metadata: dict[str, Any]) -> float:
    return clamp_duration_minutes(metadata.get("duration_minutes"), default=7) * 60.0


def normalize_scene_timeline(
    scenes: list[dict[str, Any]],
    planned_duration_seconds: float,
) -> list[dict[str, Any]]:
    """Planned (pre-render) contiguous timeline for outlines/metadata.

    Actual rendered timings are audio-first and replace these after TTS.
    """

    if not scenes:
        return []
    planned = max(1.0, float(planned_duration_seconds))
    weights = []
    for scene in scenes:
        words = len(str(scene.get("narration") or "").split())
        weights.append(max(12.0, float(words)))
    total_weight = sum(weights)
    normalized: list[dict[str, Any]] = []
    cursor = 0.0
    for index, (scene, weight) in enumerate(zip(scenes, weights)):
        duration = planned * weight / total_weight
        if index == len(scenes) - 1:
            duration = planned - cursor
        item = dict(scene)
        item["start_seconds"] = round(cursor, 3)
        item["end_seconds"] = round(cursor + duration, 3)
        item["duration_seconds"] = round(duration, 3)
        normalized.append(item)
        cursor += duration
    return normalized


# ---------------------------------------------------------------------------
# Audio-first preparation: TTS for every scene, then timings from real audio
# ---------------------------------------------------------------------------

def _sentence_timings(
    sentences: list[str],
    chunk_results: list[dict[str, Any]],
    chunk_sentence_groups: list[list[str]],
    chunk_durations: list[float],
) -> list[dict[str, Any]]:
    """Sentence start/end offsets within a scene's narration audio."""

    timings: list[dict[str, Any]] = []
    cursor = 0.0
    for group, result, duration in zip(chunk_sentence_groups, chunk_results, chunk_durations):
        words = result.get("words") or []
        # Map sentences onto word boundaries by cumulative word count.
        word_cursor = 0
        for sentence_index, sentence in enumerate(group):
            count = max(1, len(sentence.split()))
            if words and word_cursor < len(words):
                start = cursor + float(words[word_cursor].get("start") or 0)
                last = words[min(len(words) - 1, word_cursor + count - 1)]
                end = cursor + float(last.get("start") or 0) + float(last.get("duration") or 0)
            else:
                total_chars = max(1, sum(len(item) for item in group))
                offset = sum(len(item) for item in group[:sentence_index])
                start = cursor + duration * offset / total_chars
                end = start + duration * len(sentence) / total_chars
            word_cursor += count
            timings.append({"text": sentence, "start": round(start, 3), "end": round(max(end, start + 0.2), 3)})
        cursor += duration + SENTENCE_PAUSE_SECONDS
    return timings


async def _prepare_audio_async(
    scenes: list[dict[str, Any]], language: str, work_dir: Path
) -> list[dict[str, Any]]:
    voice, fallback = VOICES.get(language, VOICES["en"])
    semaphore = asyncio.Semaphore(TTS_CONCURRENCY)
    # Flatten every chunk of every scene so TTS runs concurrently (max 3).
    jobs: list[tuple[int, int, list[str]]] = []  # scene, part, sentence group
    scene_parts: list[list[tuple[str, float]]] = []
    for scene_index, scene in enumerate(scenes):
        parts = scene_spoken_parts(scene, language)
        scene_parts.append(parts)
        for part_index, (text, _silence) in enumerate(parts):
            for group in chunk_sentences(split_sentences(text)):
                jobs.append((scene_index, part_index, group))
    results = await asyncio.gather(
        *(
            _tts_chunk_cached(" ".join(group), voice, fallback, TTS_RATE, semaphore)
            for _scene, _part, group in jobs
        )
    )

    prepared: list[dict[str, Any]] = []
    for scene_index, scene in enumerate(scenes):
        parts = scene_parts[scene_index]
        audio_parts: list[Path | float] = []
        sentences: list[dict[str, Any]] = []
        narrated_chunks = 0
        total_chunks = 0
        checkpoint_pause: dict[str, float] | None = None
        cursor = 0.0  # offset inside scene narration (excluding intro pad)
        for part_index, (text, silence_after) in enumerate(parts):
            part_jobs = [
                (group, result)
                for (s_idx, p_idx, group), result in zip(jobs, results)
                if s_idx == scene_index and p_idx == part_index
            ]
            for group_index, (group, result) in enumerate(part_jobs):
                total_chunks += 1
                chunk_text = " ".join(group)
                if result.get("path") is not None:
                    duration = _probe_duration(Path(result["path"])) or estimate_speech_seconds(chunk_text, language)
                    audio_parts.append(Path(result["path"]))
                    narrated_chunks += 1
                else:
                    duration = estimate_speech_seconds(chunk_text, language)
                    audio_parts.append(duration)
                for timing in _sentence_timings(group, [result], [group], [duration]):
                    sentences.append(
                        {
                            "text": timing["text"],
                            "start": round(cursor + timing["start"], 3),
                            "end": round(cursor + timing["end"], 3),
                        }
                    )
                cursor += duration
                if group_index < len(part_jobs) - 1:
                    audio_parts.append(SENTENCE_PAUSE_SECONDS)
                    cursor += SENTENCE_PAUSE_SECONDS
            if silence_after > 0:
                checkpoint_pause = {"start": round(cursor, 3), "end": round(cursor + silence_after, 3)}
                audio_parts.append(silence_after)
                cursor += silence_after
        if not audio_parts:
            fallback_seconds = estimate_speech_seconds(str(scene.get("title") or "Scene"), language)
            audio_parts = [fallback_seconds]
            cursor = fallback_seconds
        scene_audio = work_dir / f"scene_{scene_index + 1:02d}_audio.wav"
        _assemble_audio(audio_parts, scene_audio, work_dir)
        audio_duration = _probe_duration(scene_audio) or cursor
        # Never let probing shrink the timeline below the assembled parts.
        audio_duration = max(audio_duration, cursor - 0.05)
        prepared.append(
            {
                "audio_path": scene_audio,
                "audio_duration": round(audio_duration, 3),
                "duration": round(INTRO_PAD_SECONDS + audio_duration + OUTRO_PAD_SECONDS, 3),
                "sentences": sentences,
                "voice": voice,
                "language": language,
                "narrated": narrated_chunks > 0,
                "fully_narrated": total_chunks > 0 and narrated_chunks == total_chunks,
                "failed_chunks": total_chunks - narrated_chunks,
                "checkpoint_pause": checkpoint_pause,
            }
        )
    return prepared


def prepare_scene_audio(
    scenes: list[dict[str, Any]], language: str, work_dir: Path
) -> list[dict[str, Any]]:
    return asyncio.run(_prepare_audio_async(scenes, language, work_dir))


def build_captions(sentences: list[dict[str, Any]], scene_start: float) -> list[dict[str, Any]]:
    """Caption cues (<= ~84 chars) timed from sentence timings, global clock."""

    cues: list[dict[str, Any]] = []
    for sentence in sentences:
        text = str(sentence.get("text") or "").strip()
        if not text:
            continue
        start = float(sentence.get("start") or 0)
        end = max(float(sentence.get("end") or start), start + 0.4)
        pieces: list[str] = []
        current = ""
        for word in text.split():
            if current and len(current) + len(word) + 1 > 84:
                pieces.append(current)
                current = word
            else:
                current = f"{current} {word}".strip()
        if current:
            pieces.append(current)
        total_chars = max(1, sum(len(piece) for piece in pieces))
        cursor = start
        for piece in pieces:
            piece_duration = (end - start) * len(piece) / total_chars
            cues.append(
                {
                    "start": round(scene_start + INTRO_PAD_SECONDS + cursor, 3),
                    "end": round(scene_start + INTRO_PAD_SECONDS + cursor + piece_duration, 3),
                    "text": piece,
                }
            )
            cursor += piece_duration
    return cues


def _vtt_timestamp(seconds: float) -> str:
    seconds = max(0.0, seconds)
    hours, remainder = divmod(seconds, 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{int(hours):02d}:{int(minutes):02d}:{secs:06.3f}"


def captions_to_vtt(cues: list[dict[str, Any]]) -> str:
    lines = ["WEBVTT", ""]
    for cue in cues:
        lines.append(f"{_vtt_timestamp(float(cue['start']))} --> {_vtt_timestamp(float(cue['end']))}")
        lines.append(str(cue["text"]))
        lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Timed visual states
# ---------------------------------------------------------------------------

def build_scene_states(scene: dict[str, Any], prepared: dict[str, Any]) -> list[dict[str, Any]]:
    """Visual states for one scene, synced to its narration sentences.

    State times are relative to the scene start (intro pad included). Items
    reveal in step with the sentences; the caption follows the sentence
    being spoken; checkpoint scenes get question/countdown/answer phases.
    """

    duration = float(prepared["duration"])
    audio_duration = float(prepared["audio_duration"])
    sentences = prepared.get("sentences") or []
    items = scene_items(scene)
    kind = scene_kind(scene)
    checkpoint = scene.get("checkpoint") if isinstance(scene.get("checkpoint"), dict) else {}

    # Reveal time for each item: spread across sentences, never before audio.
    reveal_times: list[float] = []
    for item_index in range(len(items)):
        if sentences:
            sentence_index = min(len(sentences) - 1, item_index * len(sentences) // max(1, len(items)))
            reveal = INTRO_PAD_SECONDS + float(sentences[sentence_index].get("start") or 0)
        else:
            reveal = INTRO_PAD_SECONDS + audio_duration * item_index / max(1, len(items))
        reveal_times.append(min(reveal, max(INTRO_PAD_SECONDS, duration - OUTRO_PAD_SECONDS - 0.2)))

    boundaries = {0.0, INTRO_PAD_SECONDS, duration}
    boundaries.update(reveal_times)
    for sentence in sentences:
        boundaries.add(INTRO_PAD_SECONDS + float(sentence.get("start") or 0))
    # Checkpoint phase boundaries: pause starts after question sentences.
    pause_start = pause_end = None
    if checkpoint:
        span = prepared.get("checkpoint_pause") or {}
        if span:
            pause_start = INTRO_PAD_SECONDS + float(span["start"])
            pause_end = INTRO_PAD_SECONDS + float(span["end"])
        else:
            try:
                pause = float(checkpoint.get("pause_seconds") or DEFAULT_CHECKPOINT_PAUSE_SECONDS)
            except (TypeError, ValueError):
                pause = DEFAULT_CHECKPOINT_PAUSE_SECONDS
            pause = max(2.5, min(10.0, pause))
            pause_end = INTRO_PAD_SECONDS + audio_duration
            pause_start = max(INTRO_PAD_SECONDS, pause_end - pause)
        boundaries.update({pause_start, pause_end})
        # One boundary per countdown second so the number visibly ticks.
        tick = math.ceil(pause_start)
        while tick < pause_end:
            boundaries.add(float(tick))
            tick += 1

    ordered = sorted(round(boundary, 3) for boundary in boundaries if 0 <= boundary <= duration)
    # Merge boundaries that are too close to see.
    merged: list[float] = []
    for boundary in ordered:
        if merged and boundary - merged[-1] < 0.35 and boundary not in (0.0, duration):
            continue
        merged.append(boundary)
    if not merged or merged[-1] < duration:
        merged.append(duration)

    states: list[dict[str, Any]] = []
    for start, end in zip(merged, merged[1:]):
        if end - start < 0.05:
            continue
        midpoint = (start + end) / 2
        revealed = sum(1 for reveal in reveal_times if reveal <= midpoint)
        if start < INTRO_PAD_SECONDS:
            revealed = 0
        caption = ""
        for sentence in sentences:
            s_start = INTRO_PAD_SECONDS + float(sentence.get("start") or 0)
            s_end = INTRO_PAD_SECONDS + float(sentence.get("end") or s_start)
            if s_start <= midpoint < s_end + SENTENCE_PAUSE_SECONDS:
                caption = str(sentence.get("text") or "")
                break
        phase = "content"
        countdown = None
        if checkpoint and pause_start is not None and pause_end is not None:
            if midpoint < pause_start:
                phase = "question"
            elif midpoint < pause_end:
                phase = "countdown"
                countdown = max(1, math.ceil(pause_end - midpoint))
                caption = ""
            else:
                phase = "answer"
        states.append(
            {
                "start": round(start, 3),
                "end": round(end, 3),
                "duration": round(end - start, 3),
                "revealed": revealed,
                "active": revealed - 1 if revealed else -1,
                "caption": caption,
                "phase": phase,
                "countdown": countdown,
                "kind": kind,
                "progress": round(midpoint / duration, 4) if duration else 1.0,
            }
        )
    if not states:
        states = [{
            "start": 0.0, "end": duration, "duration": duration, "revealed": len(items),
            "active": len(items) - 1, "caption": "", "phase": "content",
            "countdown": None, "kind": kind,
        }]
    # The final state always shows everything (summary/checkpoint answer).
    states[-1]["revealed"] = len(items)
    states[-1]["active"] = len(items) - 1 if items else -1
    return states


# ---------------------------------------------------------------------------
# Slide artwork (timed states)
# ---------------------------------------------------------------------------

_BOLD_FONTS = (
    "C:/Windows/Fonts/segoeuib.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
)
_REGULAR_FONTS = (
    "C:/Windows/Fonts/segoeui.ttf",
    "C:/Windows/Fonts/arial.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
)
_ARABIC_BOLD_FONTS = (
    "C:/Windows/Fonts/segoeuib.ttf",
    "C:/Windows/Fonts/tahomabd.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansArabic-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
)
_ARABIC_REGULAR_FONTS = (
    "C:/Windows/Fonts/segoeui.ttf",
    "C:/Windows/Fonts/tahoma.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
)
_MONO_FONTS = (
    "C:/Windows/Fonts/consola.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
)

# Set per rendered frame so _font picks glyphs for the lesson language
# (the Arabic font has no Latin glyphs and vice versa on some systems).
_RENDER_ARABIC: contextvars.ContextVar[bool] = contextvars.ContextVar(
    "semster_video_arabic", default=False
)

NAVY = (24, 34, 74)
PRIMARY = (45, 92, 214)
ACCENT = (221, 231, 252)
BODY = (30, 38, 62)
MUTED = (120, 130, 152)
FAINT = (196, 205, 224)
WHITE = (255, 255, 255)
GREEN = (22, 163, 74)
AMBER = (217, 119, 6)


def _font(size: int, *, bold: bool = False, mono: bool = False, arabic: bool | None = None):
    from PIL import ImageFont

    use_arabic = _RENDER_ARABIC.get() if arabic is None else arabic
    if mono:
        candidates = _MONO_FONTS
    elif use_arabic:
        candidates = _ARABIC_BOLD_FONTS if bold else _ARABIC_REGULAR_FONTS
    else:
        candidates = _BOLD_FONTS if bold else _REGULAR_FONTS
    for candidate in candidates:
        try:
            if Path(candidate).is_file():
                return ImageFont.truetype(candidate, size)
        except Exception:
            continue
    return ImageFont.load_default()


def _text_width(draw, text: str, font) -> float:
    try:
        return float(draw.textlength(text, font=font))
    except Exception:
        return len(text) * 9.0


def _wrap_text(draw, text: str, font, max_width: int) -> list[str]:
    words = str(text).split()
    if not words:
        return []
    lines: list[str] = []
    current = ""
    for word in words:
        trial = f"{current} {word}".strip()
        if _text_width(draw, trial, font) <= max_width or not current:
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
    while last and _text_width(draw, f"{last}…", font) > max_width:
        last = last[:-1]
    kept[-1] = f"{last.rstrip()}…"
    return kept, True


def _draw_line(draw, x: int, y: int, text: str, font, fill, *, rtl: bool = False, right_edge: int | None = None) -> None:
    """Draw one line, right-aligned with RTL shaping for Arabic when possible."""

    if rtl:
        edge = right_edge if right_edge is not None else WIDTH - 64
        width = _text_width(draw, text, font)
        try:
            draw.text((edge - width, y), text, font=font, fill=fill, direction="rtl", language="ar")
            return
        except Exception:
            draw.text((edge - width, y), text, font=font, fill=fill)
            return
    draw.text((x, y), text, font=font, fill=fill)


def _draw_wrapped(draw, text, font, fill, *, x, y, max_width, line_height, max_lines, rtl=False, right_edge=None) -> int:
    lines, _ = _trim_to_lines(draw, text, font, max_width, max_lines)
    for line in lines:
        _draw_line(draw, x, y, line, font, fill, rtl=rtl, right_edge=right_edge)
        y += line_height
    return y


def _item_state(index: int, state: dict[str, Any]) -> str:
    if index < int(state.get("revealed") or 0):
        return "active" if index == int(state.get("active") if state.get("active") is not None else -1) else "done"
    return "future"


def render_state_image(
    scene: dict[str, Any],
    state: dict[str, Any],
    index: int,
    total: int,
    lesson_title: str,
    out_path: Path,
    *,
    global_progress: float = 0.0,
) -> None:
    from PIL import Image, ImageDraw

    kind = str(state.get("kind") or scene_kind(scene))
    items = scene_items(scene)
    language = detect_language([scene.get("title"), scene.get("narration"), *items])
    rtl = language == "ar"
    _RENDER_ARABIC.set(rtl)
    image = Image.new("RGB", (WIDTH, HEIGHT), (247, 249, 253))
    draw = ImageDraw.Draw(image)

    # Header
    draw.rectangle([0, 0, WIDTH, 150], fill=NAVY)
    draw.rectangle([0, 150, WIDTH, 158], fill=PRIMARY)
    eyebrow = "SEMSTER · VIDEO LESSON" if not rtl else "درس فيديو تفاعلي"
    _draw_line(draw, 64, 24, eyebrow, _font(19, bold=True), (170, 188, 235), rtl=rtl)
    title = str(scene.get("title") or f"Scene {index}").strip()
    _draw_wrapped(draw, title, _font(38, bold=True), WHITE, x=64, y=56, max_width=WIDTH - 320,
                  line_height=46, max_lines=2, rtl=rtl)
    counter = f"{index} / {total}"
    counter_font = _font(20, bold=True)
    counter_width = int(_text_width(draw, counter, counter_font))
    pill_x = 64 if rtl else WIDTH - 64 - counter_width - 36
    draw.rounded_rectangle([pill_x, 24, pill_x + counter_width + 36, 62], radius=19, fill=(44, 60, 116))
    draw.text((pill_x + 18, 31), counter, font=counter_font, fill=WHITE)
    # Scene dots
    dot_y = 126
    for dot in range(total):
        cx = WIDTH // 2 + (dot - (total - 1) / 2) * 22
        fill = WHITE if dot == index - 1 else (90, 110, 170)
        radius = 6 if dot == index - 1 else 4
        draw.ellipse([cx - radius, dot_y - radius, cx + radius, dot_y + radius], fill=fill)

    body_top, body_bottom = 196, 560
    phase = str(state.get("phase") or "content")
    checkpoint = scene.get("checkpoint") if isinstance(scene.get("checkpoint"), dict) else {}

    if kind == "checkpoint" and checkpoint:
        _render_checkpoint(draw, checkpoint, items, state, rtl, body_top, body_bottom)
    elif kind == "equation" and items:
        _render_equation(draw, items[0], state, body_top, body_bottom)
    elif kind == "code" and items:
        _render_code(draw, items, state, body_top, body_bottom)
    elif kind == "table" and items:
        _render_table(draw, items, state, rtl, body_top, body_bottom)
    elif kind in {"flow", "steps"} and items:
        _render_steps(draw, items, state, rtl, body_top, body_bottom, flow=kind == "flow")
    else:
        _render_bullets(draw, scene, items, state, rtl, body_top, body_bottom, summary=kind == "summary")

    # Caption bar (burned-in, synced to narration sentence)
    caption = str(state.get("caption") or "").strip()
    if caption:
        caption_font = _font(26, bold=True, arabic=detect_language(caption) == "ar")
        lines, _ = _trim_to_lines(draw, caption, caption_font, WIDTH - 260, 2)
        bar_height = 34 + len(lines) * 34
        draw.rounded_rectangle([90, HEIGHT - 44 - bar_height, WIDTH - 90, HEIGHT - 44], radius=16, fill=(10, 14, 30))
        y = HEIGHT - 44 - bar_height + 14
        for line in lines:
            width = _text_width(draw, line, caption_font)
            if rtl:
                _draw_line(draw, 0, y, line, caption_font, WHITE, rtl=True, right_edge=(WIDTH + int(width)) // 2)
            else:
                draw.text(((WIDTH - width) / 2, y), line, font=caption_font, fill=WHITE)
            y += 34
    else:
        footer_font = _font(18)
        label, _ = _trim_to_lines(draw, lesson_title, footer_font, 900, 1)
        if label:
            _draw_line(draw, 64, HEIGHT - 58, label[0], footer_font, MUTED, rtl=rtl)

    # Static progress base; ffmpeg drawbox animates the fill every frame.
    draw.rectangle([0, HEIGHT - 8, WIDTH, HEIGHT], fill=(214, 221, 236))
    if global_progress > 0:
        draw.rectangle([0, HEIGHT - 8, int(WIDTH * min(1.0, global_progress)), HEIGHT], fill=PRIMARY)
    image.save(out_path, format="PNG")


def _page_items(items: list[str], state: dict[str, Any], kind: str) -> tuple[list[tuple[int, str]], int]:
    page_size = _PAGE_SIZES.get(kind, 5)
    active = max(0, int(state.get("active") or 0))
    page = active // page_size if items else 0
    start = page * page_size
    return list(enumerate(items[start:start + page_size], start=start)), page


def _render_bullets(draw, scene, items, state, rtl, top, bottom, *, summary=False) -> None:
    if not items:
        visual = str(scene.get("visual") or "").strip()
        if visual and not isinstance(scene.get("visual"), dict):
            _draw_wrapped(draw, visual, _font(30), BODY, x=64, y=top + 30, max_width=WIDTH - 160,
                          line_height=44, max_lines=5, rtl=rtl)
        return
    page_items, page = _page_items(items, state, "summary" if summary else "bullets")
    y = top + 8
    for index, item in page_items:
        status = _item_state(index, state)
        if status == "future":
            # Ghost placeholder: shape only, text reveals with narration.
            draw.rounded_rectangle([64, y + 6, WIDTH - 64, y + 54], radius=14, outline=FAINT, width=2)
            y += 72
            continue
        if status == "active":
            draw.rounded_rectangle([52, y - 6, WIDTH - 52, y + 66], radius=16, fill=ACCENT)
        marker_x = WIDTH - 96 if rtl else 64
        if summary:
            draw.ellipse([marker_x, y + 6, marker_x + 30, y + 36], fill=GREEN)
            draw.line([marker_x + 7, y + 21, marker_x + 13, y + 28], fill=WHITE, width=4)
            draw.line([marker_x + 13, y + 28, marker_x + 24, y + 12], fill=WHITE, width=4)
        else:
            draw.rounded_rectangle([marker_x + 6, y + 14, marker_x + 20, y + 28], radius=7,
                                   fill=PRIMARY if status == "active" else FAINT)
        fill = BODY if status == "active" else MUTED
        font = _font(30, bold=status == "active")
        _draw_wrapped(draw, item, font, fill, x=112, y=y, max_width=WIDTH - 240,
                      line_height=40, max_lines=2, rtl=rtl, right_edge=WIDTH - 112)
        y += 80
        if y > bottom - 40:
            break
    if len(items) > _PAGE_SIZES["bullets"]:
        _draw_line(draw, 64, bottom + 6, f"• {page + 1}", _font(18, bold=True), MUTED)


def _render_steps(draw, items, state, rtl, top, bottom, *, flow=False) -> None:
    page_items, _page = _page_items(items, state, "flow" if flow else "steps")
    y = top + 4
    for position, (index, item) in enumerate(page_items):
        status = _item_state(index, state)
        box_fill = PRIMARY if status == "active" else (ACCENT if status == "done" else (247, 249, 253))
        outline = PRIMARY if status != "future" else FAINT
        draw.rounded_rectangle([120, y, WIDTH - 120, y + 62], radius=16, fill=box_fill, outline=outline, width=2)
        number = str(index + 1)
        circle_x = WIDTH - 190 if rtl else 140
        draw.ellipse([circle_x, y + 13, circle_x + 36, y + 49],
                     fill=WHITE if status == "active" else (PRIMARY if status == "done" else FAINT))
        num_font = _font(20, bold=True)
        num_width = _text_width(draw, number, num_font)
        draw.text((circle_x + (36 - num_width) / 2, y + 19), number, font=num_font,
                  fill=PRIMARY if status == "active" else WHITE)
        if status != "future":
            fill = WHITE if status == "active" else BODY
            _draw_wrapped(draw, item, _font(27, bold=status == "active"), fill, x=196, y=y + 14,
                          max_width=WIDTH - 420, line_height=34, max_lines=1, rtl=rtl, right_edge=WIDTH - 196)
        y += 62
        if position < len(page_items) - 1:
            arrow_color = PRIMARY if status == "done" else FAINT
            cx = WIDTH // 2
            draw.line([cx, y + 2, cx, y + 18], fill=arrow_color, width=4)
            draw.polygon([(cx - 8, y + 16), (cx + 8, y + 16), (cx, y + 28)], fill=arrow_color)
            y += 30
        if y > bottom - 30:
            break


def _render_equation(draw, equation: str, state, top, bottom) -> None:
    tokens = [token for token in re.split(r"(\s*(?:=|\+|-|×|÷|/)\s*)", equation) if token.strip()]
    if not tokens:
        tokens = [equation]
    font = _font(54, bold=True)
    while len(tokens) > 1 and sum(_text_width(draw, token, font) for token in tokens) > WIDTH - 200 and font.size > 30:
        font = _font(font.size - 6, bold=True)
    total_width = sum(_text_width(draw, token, font) for token in tokens)
    x = (WIDTH - total_width) / 2
    y = (top + bottom) // 2 - 40
    draw.rounded_rectangle([70, y - 46, WIDTH - 70, y + 110], radius=22, fill=ACCENT)
    progress = float(state.get("progress") if state.get("progress") is not None else 1.0)
    active_token = min(len(tokens) - 1, int(progress * len(tokens)))
    for token_index, token in enumerate(tokens):
        fill = PRIMARY if token_index == active_token else BODY
        if token_index == active_token:
            width = _text_width(draw, token, font)
            draw.rounded_rectangle([x - 8, y - 4, x + width + 8, y + 68], radius=12, fill=WHITE)
        draw.text((x, y), token, font=font, fill=fill)
        x += _text_width(draw, token, font)


def _render_code(draw, items, state, top, bottom) -> None:
    page_items, _page = _page_items(items, state, "code")
    draw.rounded_rectangle([64, top, WIDTH - 64, bottom], radius=18, fill=(16, 22, 40))
    font = _font(24, mono=True)
    y = top + 22
    for index, line in page_items:
        status = _item_state(index, state)
        if status == "active":
            draw.rounded_rectangle([82, y - 4, WIDTH - 82, y + 34], radius=8, fill=(37, 52, 96))
        number = str(index + 1).rjust(2)
        draw.text((92, y), number, font=font, fill=(110, 128, 170))
        fill = WHITE if status == "active" else ((170, 190, 230) if status == "done" else (90, 104, 140))
        text = line[:86]
        draw.text((150, y), text, font=font, fill=fill)
        y += 38
        if y > bottom - 30:
            break


def _render_table(draw, items, state, rtl, top, bottom) -> None:
    page_items, _page = _page_items(items, state, "table")
    rows = [[cell.strip() for cell in item.split("|")] for _index, item in page_items]
    columns = max((len(row) for row in rows), default=1)
    table_x, table_width = 80, WIDTH - 160
    col_width = table_width / columns
    y = top + 6
    for position, ((index, _item), row) in enumerate(zip(page_items, rows)):
        status = _item_state(index, state)
        is_header = index == 0
        fill = NAVY if is_header else (ACCENT if status == "active" else WHITE)
        draw.rounded_rectangle([table_x, y, table_x + table_width, y + 56], radius=10,
                               fill=fill, outline=FAINT, width=1)
        if status != "future" or is_header:
            for col, cell in enumerate(row):
                cell_x = int(table_x + col * col_width) + 16
                text_fill = WHITE if is_header else BODY
                _draw_wrapped(draw, cell, _font(24, bold=is_header or status == "active"), text_fill,
                              x=cell_x, y=y + 13, max_width=int(col_width) - 28, line_height=30,
                              max_lines=1, rtl=rtl, right_edge=int(table_x + (col + 1) * col_width) - 16)
        y += 64
        if y > bottom - 30:
            break


def _render_checkpoint(draw, checkpoint, options, state, rtl, top, bottom) -> None:
    phase = str(state.get("phase") or "question")
    question = str(checkpoint.get("question") or "").strip()
    label = {"question": "CHECKPOINT — THINK", "countdown": "PAUSE AND THINK", "answer": "ANSWER"}.get(phase, "CHECKPOINT")
    if rtl:
        label = {"question": "نقطة تحقق — فكّر", "countdown": "توقف وفكّر", "answer": "الإجابة"}.get(phase, label)
    draw.rounded_rectangle([64, top, 64 + 360, top + 42], radius=21, fill=AMBER if phase != "answer" else GREEN)
    _draw_line(draw, 88, top + 8, label, _font(20, bold=True), WHITE, rtl=False)
    y = _draw_wrapped(draw, question, _font(34, bold=True), BODY, x=64, y=top + 60,
                      max_width=WIDTH - 160, line_height=44, max_lines=3, rtl=rtl)
    y += 16
    answer = str(checkpoint.get("answer") or "").strip().lower()
    labels = "ABCD"
    for index, option in enumerate(options[:6]):
        is_correct = phase == "answer" and (
            option.strip().lower() == answer or labels[index].lower() == answer
        )
        fill = (220, 252, 231) if is_correct else WHITE
        outline = GREEN if is_correct else FAINT
        draw.rounded_rectangle([90, y, WIDTH - 90, y + 54], radius=14, fill=fill, outline=outline, width=3 if is_correct else 2)
        badge_x = WIDTH - 160 if rtl else 112
        draw.ellipse([badge_x, y + 10, badge_x + 34, y + 44], fill=GREEN if is_correct else PRIMARY)
        draw.text((badge_x + 11, y + 15), labels[index], font=_font(19, bold=True), fill=WHITE)
        _draw_wrapped(draw, option, _font(26, bold=is_correct), BODY, x=168, y=y + 12,
                      max_width=WIDTH - 360, line_height=32, max_lines=1, rtl=rtl, right_edge=WIDTH - 168)
        if is_correct:
            check_x = WIDTH - 150 if not rtl else 112
            draw.line([check_x, y + 28, check_x + 10, y + 38], fill=GREEN, width=5)
            draw.line([check_x + 10, y + 38, check_x + 28, y + 14], fill=GREEN, width=5)
        y += 66
        if y > bottom - 70:
            break
    if phase == "countdown" and state.get("countdown"):
        countdown = str(state["countdown"])
        cx, cy, radius = WIDTH - 150, top + 90, 52
        draw.ellipse([cx - radius, cy - radius, cx + radius, cy + radius], fill=NAVY)
        font = _font(52, bold=True)
        width = _text_width(draw, countdown, font)
        draw.text((cx - width / 2, cy - 34), countdown, font=font, fill=WHITE)
    if phase == "answer":
        explanation = str(checkpoint.get("explanation") or "").strip()
        if explanation and y < bottom - 20:
            _draw_wrapped(draw, explanation, _font(24), MUTED, x=90, y=y + 4,
                          max_width=WIDTH - 200, line_height=32, max_lines=2, rtl=rtl)


def render_slide(scene: dict[str, Any], index: int, total: int, lesson_title: str, out_path: Path) -> None:
    """Backwards-compatible single-frame render (final revealed state)."""

    items = scene_items(scene)
    state = {
        "kind": scene_kind(scene), "revealed": len(items), "active": len(items) - 1,
        "caption": "", "phase": "answer" if scene_kind(scene) == "checkpoint" else "content",
        "countdown": None, "start": 0, "end": 1, "duration": 1,
    }
    render_state_image(scene, state, index, total, lesson_title, out_path)


# ---------------------------------------------------------------------------
# Encoding: timed states + xfade transitions, audio-first duration
# ---------------------------------------------------------------------------

def _encode_scene_segment(
    state_images: list[tuple[Path, float]],
    audio_path: Path,
    out_path: Path,
    *,
    duration_seconds: float,
    global_offset: float,
    total_duration: float,
) -> None:
    """Encode one scene: crossfading states at 30 FPS + synced narration.

    Audio is delayed by the intro pad and padded to the scene duration; it is
    never trimmed, because the duration was derived from the audio itself.
    """

    duration = max(1.0, duration_seconds)
    # Each clip except the last is extended by the transition length, so the
    # xfade chain's total duration equals the sum of state durations exactly.
    transitions = [
        min(TRANSITION_SECONDS, state_images[i][1] * 0.8, state_images[i + 1][1] * 0.8)
        for i in range(len(state_images) - 1)
    ]
    args: list[str] = ["-y"]
    for idx, (image_path, state_duration) in enumerate(state_images):
        clip_duration = state_duration + (transitions[idx] if idx < len(transitions) else 0.0)
        args += ["-loop", "1", "-framerate", str(FPS), "-t", f"{max(0.1, clip_duration):.3f}", "-i", str(image_path)]
    audio_index = len(state_images)
    args += ["-i", str(audio_path)]

    filters: list[str] = []
    for idx in range(len(state_images)):
        filters.append(f"[{idx}:v]fps={FPS},format=yuv420p,setsar=1[v{idx}]")
    current = "v0"
    elapsed = state_images[0][1]
    for idx in range(1, len(state_images)):
        transition = transitions[idx - 1]
        # Crossfade centred on the state boundary.
        offset = max(0.0, elapsed - transition / 2)
        filters.append(
            f"[{current}][v{idx}]xfade=transition=fade:duration={transition:.3f}:offset={offset:.3f}[x{idx}]"
        )
        current = f"x{idx}"
        elapsed += state_images[idx][1]
    # Animated progress bar: width grows every frame across the whole lesson.
    total = max(total_duration, duration)
    filters.append(
        f"[{current}]drawbox=x=0:y=ih-8:w='iw*min(1,({global_offset:.3f}+t)/{total:.3f})':h=8:"
        f"color=0x2D5CD6@0.95:t=fill,trim=duration={duration:.3f},setpts=PTS-STARTPTS[vout]"
    )
    fade_out_start = max(0.0, duration - 0.4)
    filters.append(
        f"[{audio_index}:a]aresample=48000,adelay={int(INTRO_PAD_SECONDS * 1000)}:all=1,"
        f"apad=whole_dur={duration:.3f},atrim=duration={duration:.3f},"
        f"loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000,"
        f"afade=t=in:st=0:d=0.3,afade=t=out:st={fade_out_start:.3f}:d=0.4[aout]"
    )
    args += [
        "-filter_complex", ";".join(filters),
        "-map", "[vout]", "-map", "[aout]",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
        "-profile:v", "high", "-level", "4.0", "-pix_fmt", "yuv420p",
        "-r", str(FPS), "-g", str(FPS * 2),
        "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2",
        "-t", f"{duration:.3f}",
        "-movflags", "+faststart",
        str(out_path),
    ]
    result = _run_ffmpeg(args)
    if result.returncode != 0 or not out_path.is_file() or out_path.stat().st_size < 1024:
        detail = redact((result.stderr or result.stdout or "unknown encoder error").strip()[-400:])
        raise VideoRenderError(f"The video encoder could not render a scene: {detail}")


def _concat_segments(
    segment_paths: list[Path],
    out_path: Path,
    work_dir: Path,
    *,
    captions_vtt: str | None = None,
    chapters: list[dict[str, Any]] | None = None,
    language: str = "en",
) -> bool:
    """Join segments; embed captions + chapters when ffmpeg accepts them.

    Returns True when the subtitle/chapter mux succeeded.
    """

    listing = work_dir / "segments.txt"
    listing.write_text(
        "".join(f"file '{path.as_posix().replace(chr(39), chr(39) + chr(92) + chr(39) + chr(39))}'\n" for path in segment_paths),
        encoding="utf-8",
    )
    base = ["-y", "-f", "concat", "-safe", "0", "-i", str(listing)]
    if captions_vtt:
        vtt_path = work_dir / "captions.vtt"
        vtt_path.write_text(captions_vtt, encoding="utf-8")
        args = [*base, "-i", str(vtt_path)]
        if chapters:
            metadata_path = work_dir / "chapters.ffmeta"
            lines = [";FFMETADATA1"]
            for chapter in chapters:
                title = str(chapter.get("title") or "Scene").replace("\n", " ").replace("=", "-")
                lines += [
                    "[CHAPTER]", "TIMEBASE=1/1000",
                    f"START={int(float(chapter['start']) * 1000)}",
                    f"END={int(float(chapter['end']) * 1000)}",
                    f"title={title}",
                ]
            metadata_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            args += ["-i", str(metadata_path), "-map_metadata", "2"]
        args += [
            "-map", "0:v", "-map", "0:a", "-map", "1:s",
            "-c:v", "copy", "-c:a", "copy", "-c:s", "mov_text",
            "-metadata:s:s:0", f"language={'ara' if language == 'ar' else 'eng'}",
            "-metadata:s:s:0", "title=Captions",
            "-movflags", "+faststart", str(out_path),
        ]
        result = _run_ffmpeg(args)
        if result.returncode == 0 and out_path.is_file() and out_path.stat().st_size > 2048:
            return True
    result = _run_ffmpeg([*base, "-c", "copy", "-movflags", "+faststart", str(out_path)])
    if result.returncode != 0 or not out_path.is_file():
        detail = redact((result.stderr or result.stdout or "unknown concat error").strip()[-400:])
        raise VideoRenderError(f"The video encoder could not join the scenes: {detail}")
    return False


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


def _job_cancelled(owner_id: str, job_id: str) -> bool:
    current = store.get_job(owner_id, job_id)
    return current is None or current["status"] == "CANCELLED"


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
    scenes = _scenes(metadata)
    if not scenes:
        raise VideoRenderError("The lesson plan has no scenes to render.")
    lesson_title = str(metadata.get("title") or artifact.get("title") or "Study lesson").strip()
    planned_seconds = _planned_duration_seconds(metadata)
    language = detect_language(
        [lesson_title, *[scene.get("narration") for scene in scenes],
         *[item for scene in scenes for item in scene_items(scene)]]
    )

    _update_progress(
        owner_id, job_id, str(target_artifact_id), 15,
        render_state="rendering",
        note="Synthesizing narration first so visuals sync to the actual voice.",
    )

    output_dir = STUDY_ARTIFACTS_DIR / owner_hash(owner_id) / str(target_artifact_id)
    output_dir.mkdir(parents=True, exist_ok=True)
    slug = _safe_slug(artifact.get("title") or "lesson")
    relative_key = f"{owner_hash(owner_id)}/{target_artifact_id}/{slug}.mp4"
    captions_key = f"{owner_hash(owner_id)}/{target_artifact_id}/{slug}.vtt"
    final_path = STUDY_ARTIFACTS_DIR / relative_key

    with tempfile.TemporaryDirectory(prefix="semster_video_") as tmp:
        work_dir = Path(tmp)
        prepared = prepare_scene_audio(scenes, language, work_dir)
        _prune_tts_cache()
        if _job_cancelled(owner_id, job_id):
            return
        total_duration = round(sum(item["duration"] for item in prepared), 3)
        segment_paths: list[Path] = []
        scene_results: list[dict[str, Any]] = []
        chapters: list[dict[str, Any]] = []
        all_cues: list[dict[str, Any]] = []
        checkpoints: list[dict[str, Any]] = []
        cursor = 0.0
        previous_last_image: Path | None = None
        total = len(scenes)
        for position, (scene, audio) in enumerate(zip(scenes, prepared), start=1):
            if _job_cancelled(owner_id, job_id):
                return
            states = build_scene_states(scene, audio)
            rendered: list[tuple[Path, float]] = []
            for state_index, state in enumerate(states):
                frame_path = work_dir / f"scene_{position:02d}_state_{state_index:02d}.png"
                render_state_image(
                    scene, state, position, total, lesson_title, frame_path,
                    global_progress=(cursor + float(state["start"])) / max(1.0, total_duration),
                )
                rendered.append((frame_path, float(state["duration"])))
            state_images = rendered
            # Crossfade from the previous scene's final frame during the intro
            # pad: it takes the first state's slot, keeping total duration and
            # narration sync unchanged.
            if previous_last_image is not None and len(rendered) > 1:
                intro = min(INTRO_PAD_SECONDS, rendered[0][1])
                if intro > 0.1:
                    remainder = rendered[0][1] - intro
                    state_images = [(previous_last_image, intro)]
                    if remainder > 0.05:
                        state_images.append((rendered[0][0], remainder))
                    state_images.extend(rendered[1:])
            previous_last_image = rendered[-1][0] if rendered else previous_last_image
            segment_path = work_dir / f"scene_{position:02d}.mp4"
            _encode_scene_segment(
                state_images,
                Path(audio["audio_path"]),
                segment_path,
                duration_seconds=float(audio["duration"]),
                global_offset=cursor,
                total_duration=total_duration,
            )
            segment_paths.append(segment_path)
            scene_start, scene_end = cursor, cursor + float(audio["duration"])
            cues = build_captions(audio.get("sentences") or [], scene_start)
            all_cues.extend(cues)
            chapters.append({"title": scene.get("title"), "start": round(scene_start, 3), "end": round(scene_end, 3)})
            checkpoint = scene.get("checkpoint") if isinstance(scene.get("checkpoint"), dict) else None
            if checkpoint:
                checkpoints.append({
                    "scene_index": position,
                    "question": checkpoint.get("question"),
                    "options": _as_text_list(checkpoint.get("options"), 6),
                    "answer": checkpoint.get("answer"),
                    "start": round(scene_start, 3),
                    "end": round(scene_end, 3),
                })
            scene_results.append({
                "index": position,
                "title": scene.get("title"),
                "kind": scene_kind(scene),
                "start_seconds": round(scene_start, 3),
                "end_seconds": round(scene_end, 3),
                "duration_seconds": round(float(audio["duration"]), 3),
                "audio_duration_seconds": audio["audio_duration"],
                "narrated": bool(audio["narrated"]),
                "fully_narrated": bool(audio["fully_narrated"]),
                "voice": audio["voice"],
                "language": language,
                "states": len(states),
                "captions": cues,
            })
            cursor = scene_end
            _update_progress(
                owner_id, job_id, str(target_artifact_id),
                30 + int(55 * position / total),
                render_state="rendering",
                note=f"Rendered scene {position} of {total} with synced narration and motion.",
            )

        if not segment_paths:
            raise VideoRenderError("No scenes could be rendered.")
        vtt = captions_to_vtt(all_cues)
        combined = work_dir / "lesson.mp4"
        embedded = _concat_segments(
            segment_paths, combined, work_dir,
            captions_vtt=vtt if all_cues else None,
            chapters=chapters, language=language,
        )
        duration_seconds = probe_video(combined, expected_duration=total_duration)
        staged = output_dir / ".lesson.mp4.tmp"
        staged.write_bytes(combined.read_bytes())
        staged.replace(final_path)
        captions_path = STUDY_ARTIFACTS_DIR / captions_key
        captions_path.write_text(vtt, encoding="utf-8")
        size_bytes = final_path.stat().st_size
        if size_bytes < 2048:
            final_path.unlink(missing_ok=True)
            raise VideoRenderError("The rendered video file is unexpectedly small.")

    narrated_scenes = sum(1 for item in scene_results if item["narrated"])
    fully = sum(1 for item in scene_results if item["fully_narrated"])
    if fully == total:
        audio_mode = "narrated"
        note = "Video rendered with animated synced visuals, captions, checkpoints and natural narration."
    elif narrated_scenes > 0:
        audio_mode = "partial_narration"
        note = (
            f"Video rendered with animated synced visuals and captions; narration succeeded for "
            f"{narrated_scenes} of {total} scenes, the rest use timed silent audio because the "
            "narration service failed for part of the lesson."
        )
    else:
        audio_mode = "silent"
        note = "Video rendered with animated synced visuals and captions but silent audio because the narration service was unavailable."

    if _job_cancelled(owner_id, job_id):
        final_path.unlink(missing_ok=True)
        return
    rendered_scenes = []
    for scene, result in zip(scenes, scene_results):
        merged = dict(scene)
        merged.update({
            "start_seconds": result["start_seconds"],
            "end_seconds": result["end_seconds"],
            "duration_seconds": result["duration_seconds"],
            "audio_duration_seconds": result["audio_duration_seconds"],
            "narrated": result["narrated"],
            "voice": result["voice"],
            "kind": result["kind"],
        })
        rendered_scenes.append(merged)
    final_metadata = dict(metadata)
    final_metadata.update({
        "status": "COMPLETED",
        "render_state": "completed",
        "render_progress": 100,
        "render_error": None,
        "note": note,
        "audio_mode": audio_mode,
        "language": language,
        "voice": voice_for_language(language),
        "scenes_rendered": len(scene_results),
        "planned_duration_seconds": planned_seconds,
        "actual_duration_seconds": duration_seconds,
        "scenes": rendered_scenes,
        "scene_results": scene_results,
        "chapters": chapters,
        "captions": all_cues,
        "captions_vtt": vtt,
        "checkpoints": checkpoints,
        "video": {
            "mime_type": "video/mp4",
            "size_bytes": size_bytes,
            "duration_seconds": duration_seconds,
            "width": WIDTH,
            "height": HEIGHT,
            "fps": FPS,
            "codec": "h264/aac",
            "audio_mode": audio_mode,
            "captions_embedded": embedded,
            "captions_key": captions_key,
            "chapters_embedded": embedded,
        },
        "rendered_at": store.now_iso(),
    })
    updated = store.update_artifact(
        owner_id, str(target_artifact_id),
        status="COMPLETED", metadata=final_metadata, storage_key=relative_key,
    )
    if updated is None:
        final_path.unlink(missing_ok=True)
        raise VideoRenderError("The lesson artifact could not be updated after rendering.")
    store.update_job(owner_id, job_id, "COMPLETED", progress=100, error=None)
