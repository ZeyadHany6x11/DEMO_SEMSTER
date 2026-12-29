"""Render study video lesson plans into real, playable MP4 artifacts.

Audio-first pipeline: narration is synthesized first (edge-tts, one natural
voice per lesson, sentence chunks with word-boundary timings, cached and
retried), the actual audio duration is probed, and only then is the visual
timeline built — so speech is never trimmed to fit a predetermined scene
length. Video v3 renders TRUE 60 FPS frames: every frame is composited with
Pillow (cached background/header/card sprites, eased slide/fade/scale item
reveals synced to the exact narration word that mentions each item, karaoke
word-highlight captions, drifting particles, pulsing highlights, animated
flow arrows and checkpoint countdown ring) and piped raw to ffmpeg libx264.
Future items are never drawn as empty ghost boxes — the layout reflows
smoothly as each item arrives. A WebVTT caption sidecar, embedded subtitle
stream, chapter markers and interactive checkpoint metadata (for the web
player overlay) are produced alongside the MP4. Failures bubble up with a
concise reason; if narration synthesis fails a scene falls back to timed
silent audio and that is recorded honestly in the artifact metadata.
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
FPS = 60
MAX_SCENES = 20
TTS_TIMEOUT_SECONDS = 60
MIN_DURATION_MINUTES = 1
MAX_DURATION_MINUTES = 15
INTRO_PAD_SECONDS = 0.45
OUTRO_PAD_SECONDS = 0.65
TRANSITION_SECONDS = 0.4
SENTENCE_PAUSE_SECONDS = 0.35
DEFAULT_CHECKPOINT_PAUSE_SECONDS = 4.0
TTS_RATE = "-4%"
TTS_PITCH = "+0Hz"
TTS_CONCURRENCY = 3

# One voice per lesson, chosen by the lesson's dominant language. The second
# entry is a same-language fallback used only if the primary voice fails.
# Ava is edge-tts' most natural/expressive en-US voice; AndrewMultilingual is
# the fallback. Salma (Egyptian Arabic) matches the students' dialect.
VOICES = {
    "ar": ("ar-EG-SalmaNeural", "ar-EG-ShakirNeural"),
    "en": ("en-US-AvaNeural", "en-US-AndrewMultilingualNeural"),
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


def _safe_unlink(path: Path) -> None:
    """Delete a temp file; on Windows a just-closed ffmpeg log can still be
    locked by the OS/antivirus for a moment (WinError 32) — never fail a
    finished render over cleanup."""
    try:
        path.unlink(missing_ok=True)
    except OSError:
        pass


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
    return hashlib.sha256(f"{voice}\0{rate}\0{TTS_PITCH}\0{text}".encode("utf-8")).hexdigest()


async def _tts_once(text: str, voice: str, rate: str) -> tuple[bytes, list[dict[str, Any]]]:
    import edge_tts

    communicate = edge_tts.Communicate(text, voice, rate=rate, pitch=TTS_PITCH, boundary="WordBoundary")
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
            with tempfile.TemporaryDirectory(prefix="semster_tts_", ignore_cleanup_errors=True) as tmp:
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
    items: list[str] = []
    for key in ("items", "steps", "points", "bullets"):
        items = _as_text_list(data.get(key))
        if items:
            break
    if not items:
        items = _as_text_list(scene.get("on_screen_text")) or _as_text_list(scene.get("bullets"))
    if items:
        # Guard: if narration enumerates things ("combines linguistics,
        # computer science, mathematics, and statistics") every enumerated
        # item must appear on screen — never a missing math/statistics.
        if kind in {"bullets", "title", "summary", "steps"}:
            known = {_normalize_token(item) for item in items}
            for extra in enumeration_items(
                str(scene.get("narration") or scene.get("spoken_text") or "")):
                if _normalize_token(extra) not in known and len(items) < 8:
                    items.append(extra)
                    known.add(_normalize_token(extra))
        return items
    visual_text = str(scene.get("visual") or "").strip()
    if kind == "flow" and visual_text:
        return [part.strip() for part in re.split(r"->|→", visual_text) if part.strip()][:8]
    narration = str(scene.get("narration") or scene.get("spoken_text") or "").strip()
    return split_sentences(clean_spoken_text(narration))[:6]


_ENUMERATION_RE = re.compile(
    r"(?:combines?|includes?|including|consists? of|composed of|made up of|"
    r"such as|namely|يجمع بين|يشمل|يتكون من|يتكوّن من|مثل)\s+([^.!?؟]+)",
    re.I,
)


def _normalize_token(text: Any) -> str:
    """Loose token normalization for item<->narration matching (EN/AR)."""

    cleaned = re.sub(r"[\u064b-\u0652\u0640]", "", str(text or "").lower())
    cleaned = cleaned.replace("ة", "ه").replace("ى", "ي").replace("إ", "ا").replace("أ", "ا")
    cleaned = re.sub(r"[^\w\u0600-\u06ff ]+", " ", cleaned)
    return " ".join(cleaned.split())


def enumeration_items(narration: str) -> list[str]:
    """Items a narration sentence enumerates, e.g. 'combines A, B, and C'."""

    items: list[str] = []
    for match in _ENUMERATION_RE.finditer(clean_spoken_text(narration)):
        tail = match.group(1)
        parts = re.split(r",|،|\band\b|\bor\b|\sو\s", tail)
        cleaned_parts = []
        for part in parts:
            part = re.sub(r"^(the|a|an)\s+", "", part.strip(" ."), flags=re.I)
            words = part.split()
            if 1 <= len(words) <= 4 and len(part) >= 3 and not any(
                    word.lower() in {"is", "are", "was", "were", "that", "which", "with", "for"}
                    for word in words):
                cleaned_parts.append(part[:1].upper() + part[1:])
        if len(cleaned_parts) >= 3:
            items.extend(cleaned_parts)
    seen: list[str] = []
    for item in items:
        if _normalize_token(item) not in {_normalize_token(x) for x in seen}:
            seen.append(item)
    return seen[:8]


_SYNC_STOP = {
    "the", "and", "for", "with", "from", "that", "this", "into", "are",
    "used", "using", "each", "when", "then", "than", "over", "under",
    "في", "من", "إلى", "على", "أن", "ما", "هو", "هي", "مع", "عن", "بين",
}


def _item_keywords(item: str) -> list[str]:
    return [w for w in _normalize_token(item).split()
            if len(w) >= 3 and w not in _SYNC_STOP]


def item_reveal_times(
    items: list[str],
    sentences: list[dict[str, Any]],
    words: list[dict[str, Any]],
    audio_duration: float,
) -> list[float]:
    """Scene-relative reveal time per item (intro pad included).

    Perfect sync first: find the narration word that mentions the item
    (keyword match over edge-tts word boundaries, searched in order) and
    reveal exactly then. Fallback: spread across sentences / evenly.
    """

    duration = INTRO_PAD_SECONDS + audio_duration + OUTRO_PAD_SECONDS
    latest = max(INTRO_PAD_SECONDS, duration - OUTRO_PAD_SECONDS - 0.25)
    word_tokens = [_normalize_token(w.get("text")) for w in words]
    reveals: list[float] = []
    search_from = 0
    for item_index, item in enumerate(items):
        reveal: float | None = None
        keywords = _item_keywords(item)
        if keywords and word_tokens:
            # Prefer a consecutive phrase match, then any keyword.
            phrase = _normalize_token(item).split()
            found_at = None
            if len(phrase) >= 2:
                for start in range(search_from, len(word_tokens) - len(phrase) + 1):
                    if word_tokens[start:start + len(phrase)] == phrase:
                        found_at = start
                        break
            if found_at is None:
                for start in range(search_from, len(word_tokens)):
                    if word_tokens[start] in keywords:
                        found_at = start
                        break
            if found_at is not None:
                reveal = INTRO_PAD_SECONDS + float(words[found_at].get("start") or 0)
                search_from = found_at + 1
        if reveal is None:
            if sentences:
                s_idx = min(len(sentences) - 1,
                            item_index * len(sentences) // max(1, len(items)))
                reveal = INTRO_PAD_SECONDS + float(sentences[s_idx].get("start") or 0)
            else:
                reveal = INTRO_PAD_SECONDS + audio_duration * item_index / max(1, len(items))
        reveal = min(max(reveal, INTRO_PAD_SECONDS), latest)
        if reveals and reveal < reveals[-1]:
            reveal = reveals[-1]
        reveals.append(round(reveal, 3))
    return reveals


def karaoke_words(
    sentences: list[dict[str, Any]], words: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Caption sentences with per-word timings for karaoke highlighting.

    Word timings come from edge-tts WordBoundary when available; otherwise
    they are interpolated across the sentence duration by word length.
    Times are scene-relative (intro pad included).
    """

    result: list[dict[str, Any]] = []
    word_cursor = 0
    for sentence in sentences:
        text = str(sentence.get("text") or "").strip()
        if not text:
            continue
        start = INTRO_PAD_SECONDS + float(sentence.get("start") or 0)
        end = INTRO_PAD_SECONDS + max(float(sentence.get("end") or 0),
                                      float(sentence.get("start") or 0) + 0.4)
        tokens = text.split()
        timed: list[dict[str, Any]] = []
        usable = words[word_cursor:word_cursor + len(tokens)]
        if len(usable) == len(tokens) and usable:
            for token, word in zip(tokens, usable):
                w_start = INTRO_PAD_SECONDS + float(word.get("start") or 0)
                w_end = w_start + max(0.08, float(word.get("duration") or 0.25))
                timed.append({"text": token, "start": round(w_start, 3),
                              "end": round(w_end, 3)})
            word_cursor += len(tokens)
        else:
            total = max(1, sum(len(t) + 1 for t in tokens))
            cursor = start
            for token in tokens:
                span = (end - start) * (len(token) + 1) / total
                timed.append({"text": token, "start": round(cursor, 3),
                              "end": round(cursor + span, 3)})
                cursor += span
            word_cursor += len(usable)
        result.append({"text": text, "start": round(start, 3),
                       "end": round(end, 3), "words": timed})
    return result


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
        scene_words: list[dict[str, Any]] = []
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
                # Word-boundary timings (karaoke + item sync), scene clock.
                chunk_words = result.get("words") or []
                if chunk_words:
                    for word in chunk_words:
                        scene_words.append({
                            "text": str(word.get("text") or ""),
                            "start": round(cursor + float(word.get("start") or 0), 3),
                            "duration": round(max(0.05, float(word.get("duration") or 0.25)), 3),
                        })
                else:  # TTS failed / no boundaries: interpolate by word length
                    tokens = chunk_text.split()
                    total_chars = max(1, sum(len(t) + 1 for t in tokens))
                    word_cursor = cursor
                    for token in tokens:
                        span = duration * (len(token) + 1) / total_chars
                        scene_words.append({"text": token,
                                            "start": round(word_cursor, 3),
                                            "duration": round(span, 3)})
                        word_cursor += span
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
                "words": scene_words,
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

    # Reveal each item when narration mentions it (word-boundary sync).
    reveal_times = item_reveal_times(
        items, sentences, prepared.get("words") or [], audio_duration)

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


# --- Dynamic themes ---------------------------------------------------------
# One palette family per lesson (hash of the lesson title), with the accent
# rotating per scene, so no two lessons — and no two scenes — look identical.
# Each theme: gradient stops, primary, rotating accents, card, ink, muted.

THEMES: tuple[dict[str, Any], ...] = (
    {"name": "midnight", "bg": ((13, 20, 48), (35, 48, 110)), "primary": (56, 120, 246),
     "accents": ((56, 189, 248), (167, 139, 250), (52, 211, 153), (251, 191, 36)),
     "card": (255, 255, 255), "ink": (22, 30, 58), "muted": (105, 118, 148)},
    {"name": "sunset", "bg": ((46, 16, 64), (124, 45, 90)), "primary": (244, 114, 182),
     "accents": ((251, 146, 60), (244, 114, 182), (250, 204, 21), (45, 212, 191)),
     "card": (255, 251, 245), "ink": (58, 26, 48), "muted": (140, 105, 128)},
    {"name": "forest", "bg": ((6, 42, 38), (16, 92, 74)), "primary": (16, 185, 129),
     "accents": ((163, 230, 53), (45, 212, 191), (250, 204, 21), (56, 189, 248)),
     "card": (248, 255, 250), "ink": (16, 48, 40), "muted": (100, 130, 118)},
    {"name": "royal", "bg": ((30, 16, 72), (88, 44, 160)), "primary": (147, 92, 246),
     "accents": ((192, 132, 252), (96, 165, 250), (244, 114, 182), (52, 211, 153)),
     "card": (252, 250, 255), "ink": (38, 26, 72), "muted": (122, 110, 152)},
    {"name": "ocean", "bg": ((4, 47, 76), (8, 105, 140)), "primary": (14, 165, 233),
     "accents": ((45, 212, 191), (125, 211, 252), (250, 204, 21), (251, 146, 60)),
     "card": (247, 253, 255), "ink": (12, 44, 66), "muted": (96, 126, 146)},
    {"name": "ember", "bg": ((52, 20, 14), (128, 52, 22)), "primary": (249, 115, 22),
     "accents": ((251, 191, 36), (248, 113, 113), (52, 211, 153), (96, 165, 250)),
     "card": (255, 250, 243), "ink": (62, 32, 18), "muted": (148, 112, 92)},
)

_THEME: contextvars.ContextVar[dict[str, Any]] = contextvars.ContextVar(
    "study_video_theme", default=THEMES[0])


def theme_for_lesson(lesson_title: str, scene_index: int = 1, kind: str = "") -> dict[str, Any]:
    """Deterministic per-lesson theme; accent + pattern rotate per scene."""

    digest = hashlib.sha256((lesson_title or "lesson").encode("utf-8")).digest()
    base = THEMES[digest[0] % len(THEMES)]
    accent = base["accents"][(scene_index - 1 + digest[1]) % len(base["accents"])]
    theme = dict(base)
    theme["accent"] = accent
    theme["pattern"] = (scene_index + digest[2]) % 3  # dots / rings / diagonal
    theme["kind"] = kind
    return theme


def _theme() -> dict[str, Any]:
    return _THEME.get()


def _mix(a: tuple[int, int, int], b: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))  # type: ignore[return-value]


def _gradient_image(theme: dict[str, Any], phase: float):
    """Vertical gradient + slowly drifting decorative shapes (bg motion)."""

    from PIL import Image, ImageDraw

    top, bottom = theme["bg"]
    strip = Image.new("RGB", (1, HEIGHT))
    for y in range(HEIGHT):
        strip.putpixel((0, y), _mix(top, bottom, y / max(1, HEIGHT - 1)))
    image = strip.resize((WIDTH, HEIGHT))
    overlay = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    accent = theme["accent"]
    drift = (phase * 14) % 90
    # Large soft blobs drifting diagonally with time.
    for cx, cy, radius, alpha in (
        (WIDTH - 140 + drift, 90 - drift * 0.4, 230, 46),
        (70 - drift * 0.6, HEIGHT - 80 + drift * 0.3, 200, 38),
        (WIDTH // 2 + drift, HEIGHT + 60, 260, 26),
    ):
        draw.ellipse([cx - radius, cy - radius, cx + radius, cy + radius],
                     fill=(*accent, alpha))
    pattern = theme.get("pattern", 0)
    if pattern == 0:  # dot grid, top corner
        for row in range(5):
            for col in range(9):
                x, y = WIDTH - 300 + col * 30, 190 + row * 30
                draw.ellipse([x, y, x + 6, y + 6], fill=(255, 255, 255, 52))
    elif pattern == 1:  # concentric rings, bottom corner
        for radius in (46, 86, 126, 166):
            cx, cy = WIDTH - 90, HEIGHT - 60
            draw.ellipse([cx - radius, cy - radius, cx + radius, cy + radius],
                         outline=(255, 255, 255, 44), width=3)
    else:  # diagonal stripes
        for offset in range(-2, 7):
            x = WIDTH - 340 + offset * 56 + drift * 0.5
            draw.line([x, 170, x + 130, 330], fill=(255, 255, 255, 30), width=10)
    return Image.alpha_composite(image.convert("RGBA"), overlay).convert("RGB")


def _card(draw, box, *, fill, radius=18, shadow=True, outline=None, width=1) -> None:
    if shadow:
        draw.rounded_rectangle([box[0] + 4, box[1] + 7, box[2] + 4, box[3] + 7],
                               radius=radius, fill=(0, 0, 0))
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def _shadowed_card(image, box, *, fill, radius=18, outline=None, width=1) -> None:
    """Card with a soft drop shadow composited under it."""

    from PIL import Image, ImageDraw, ImageFilter

    # Blur only the card's neighbourhood, not the whole frame (speed).
    pad = 22
    region = [max(0, box[0] - pad), max(0, box[1] - pad),
              min(WIDTH, box[2] + pad), min(HEIGHT, box[3] + pad)]
    shadow = Image.new("RGBA", (region[2] - region[0], region[3] - region[1]),
                       (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(shadow)
    sdraw.rounded_rectangle(
        [box[0] - region[0] + 3, box[1] - region[1] + 8,
         box[2] - region[0] + 3, box[3] - region[1] + 8],
        radius=radius, fill=(0, 0, 0, 110))
    base = image.crop(region).convert("RGBA")
    image.paste(Image.alpha_composite(
        base, shadow.filter(ImageFilter.GaussianBlur(7))).convert("RGB"),
        (region[0], region[1]))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def _anim_offset(state: dict[str, Any], index: int, rtl: bool) -> tuple[int, float]:
    """Slide-in offset + alpha for the item currently animating in."""

    progress = state.get("anim_progress")
    if progress is None or int(state.get("anim_item", -1)) != index:
        return 0, 1.0
    eased = 1 - (1 - float(progress)) ** 3
    direction = 1 if rtl else -1
    return int(direction * (1 - eased) * 70), 0.25 + 0.75 * eased


_KEYWORD_STOP = {
    "the", "and", "for", "with", "from", "that", "this", "into", "are", "was",
    "used", "using", "uses", "ordering", "order", "first", "each", "when",
    "في", "من", "إلى", "على", "أن", "ما", "هو", "هي", "مع", "عن",
}


def scene_keywords(scene: dict[str, Any], items: list[str], limit: int = 4) -> list[str]:
    """Keyword chips: planner-supplied first, else derived from the items."""

    data = _visual_data(scene)
    supplied = _as_text_list(scene.get("keywords") or data.get("keywords"), limit)
    if supplied:
        return supplied
    seen: list[str] = []
    for item in items:
        for word in re.findall(r"[\w\u0600-\u06ff]{4,}", item):
            if len(word) < 5 and not word.isupper():
                continue
            if word.lower() not in _KEYWORD_STOP and word not in seen:
                seen.append(word)
            if len(seen) >= limit:
                return seen
    return seen


def _draw_chips(draw, chips: list[str], rtl: bool, y: int) -> None:
    theme = _theme()
    font = _font(19, bold=True)
    if rtl:
        chips = chips[::-1]
    widths = [int(_text_width(draw, chip, font)) + 34 for chip in chips]
    total = sum(widths) + 12 * max(0, len(chips) - 1)
    x = WIDTH - 64 - total if rtl else 64
    for chip, width in zip(chips, widths):
        draw.rounded_rectangle([x, y, x + width, y + 38], radius=19,
                               fill=theme["accent"])
        _draw_line(draw, x + 17, y + 7, chip, font, (16, 20, 36), rtl=rtl,
                   right_edge=x + width - 17)
        x += width + 12


def _render_state_image_legacy(
    scene: dict[str, Any],
    state: dict[str, Any],
    index: int,
    total: int,
    lesson_title: str,
    out_path: Path,
    *,
    global_progress: float = 0.0,
    theme: dict[str, Any] | None = None,
) -> None:
    from PIL import ImageDraw

    kind = str(state.get("kind") or scene_kind(scene))
    items = scene_items(scene)
    language = detect_language([scene.get("title"), scene.get("narration"), *items])
    rtl = language == "ar"
    _RENDER_ARABIC.set(rtl)
    theme = theme or theme_for_lesson(lesson_title, index, kind)
    _THEME.set(theme)
    phase = float(state.get("bg_phase") or state.get("start") or 0)
    image = _gradient_image(theme, phase)
    draw = ImageDraw.Draw(image)

    # Header: eyebrow, big title, subtitle, scene counter, kind badge.
    eyebrow = "SEMSTER · VIDEO LESSON" if not rtl else "درس فيديو تفاعلي"
    _draw_line(draw, 64, 30, eyebrow, _font(19, bold=True), theme["accent"], rtl=rtl)
    title = str(scene.get("title") or f"Scene {index}").strip()
    title_font = _font(46 if kind == "title" else 40, bold=True)
    _draw_wrapped(draw, title, title_font, WHITE, x=64, y=62,
                  max_width=WIDTH - 340, line_height=50, max_lines=2, rtl=rtl)
    subtitle = str(scene.get("subtitle") or _visual_data(scene).get("subtitle") or "").strip()
    if subtitle and kind != "title":
        _draw_wrapped(draw, subtitle, _font(23), (214, 224, 248), x=64, y=150,
                      max_width=WIDTH - 340, line_height=30, max_lines=1, rtl=rtl)
    counter = f"{index} / {total}"
    counter_font = _font(20, bold=True, arabic=False)
    counter_width = int(_text_width(draw, counter, counter_font))
    pill_x = 64 if rtl else WIDTH - 64 - counter_width - 38
    draw.rounded_rectangle([pill_x, 28, pill_x + counter_width + 38, 68],
                           radius=20, fill=(255, 255, 255))
    draw.text((pill_x + 19, 37), counter, font=counter_font, fill=theme["ink"])
    kind_label = kind.replace("_", " ").upper()
    kind_font = _font(17, bold=True, arabic=False)
    kind_width = int(_text_width(draw, kind_label, kind_font)) + 30
    kind_x = 64 if rtl else WIDTH - 64 - kind_width
    draw.rounded_rectangle([kind_x, 80, kind_x + kind_width, 114], radius=17,
                           outline=theme["accent"], width=2)
    draw.text((kind_x + 15, 87), kind_label, font=kind_font, fill=theme["accent"])
    # Scene dots
    dot_y = 172
    for dot in range(total):
        cx = WIDTH // 2 + (dot - (total - 1) / 2) * 22
        fill = theme["accent"] if dot == index - 1 else (255, 255, 255)
        radius = 6 if dot == index - 1 else 3
        draw.ellipse([cx - radius, dot_y - radius, cx + radius, dot_y + radius], fill=fill)
    draw.rectangle([64, 190, 64 + 84, 196], fill=theme["accent"])

    body_top, body_bottom = 222, 566
    checkpoint = scene.get("checkpoint") if isinstance(scene.get("checkpoint"), dict) else {}
    chips = scene_keywords(scene, items) if kind in {"bullets", "summary", "title", "steps"} else []
    if chips:
        _draw_chips(draw, chips, rtl, 206)
        body_top = 262

    if kind == "checkpoint" and checkpoint:
        _render_checkpoint(image, draw, checkpoint, items, state, rtl, body_top, body_bottom)
    elif kind == "equation" and items:
        _render_equation(image, draw, items[0], state, body_top, body_bottom)
    elif kind == "code" and items:
        _render_code(image, draw, items, state, body_top, body_bottom)
    elif kind == "table" and items:
        _render_table(image, draw, items, state, rtl, body_top, body_bottom)
    elif kind == "flow" and items and len(items) <= 4:
        _render_flow(image, draw, items, state, rtl, body_top, body_bottom)
    elif kind in {"flow", "steps"} and items:
        _render_steps(image, draw, items, state, rtl, body_top, body_bottom, flow=kind == "flow")
    elif kind == "title":
        _render_title(image, draw, scene, items, state, rtl, body_top, body_bottom)
    else:
        _render_bullets(image, draw, scene, items, state, rtl, body_top, body_bottom,
                        summary=kind == "summary")

    example = str(scene.get("example") or _visual_data(scene).get("example") or "").strip()
    caption = str(state.get("caption") or "").strip()
    if example and kind in {"bullets", "steps", "equation"} and not caption:
        box = [64, HEIGHT - 132, WIDTH - 64, HEIGHT - 52]
        _shadowed_card(image, box, fill=(255, 255, 255), radius=16)
        draw = ImageDraw.Draw(image)
        draw.rectangle([box[0], box[1], box[0] + 10, box[3]], fill=theme["accent"])
        label = "مثال" if rtl else "EXAMPLE"
        _draw_line(draw, 96, box[1] + 12, label, _font(18, bold=True),
                   theme["primary"], rtl=rtl)
        _draw_wrapped(draw, example, _font(24), theme["ink"], x=96, y=box[1] + 38,
                      max_width=WIDTH - 220, line_height=32, max_lines=1, rtl=rtl)

    # Caption bar (burned-in, synced to narration sentence)
    if caption:
        caption_font = _font(26, bold=True, arabic=detect_language(caption) == "ar")
        lines, _ = _trim_to_lines(draw, caption, caption_font, WIDTH - 280, 2)
        bar_height = 36 + len(lines) * 34
        draw.rounded_rectangle([90, HEIGHT - 46 - bar_height, WIDTH - 90, HEIGHT - 46],
                               radius=18, fill=(8, 10, 24))
        draw.rectangle([90, HEIGHT - 46 - bar_height, WIDTH - 90,
                        HEIGHT - 42 - bar_height], fill=theme["accent"])
        y = HEIGHT - 46 - bar_height + 16
        for line in lines:
            width = _text_width(draw, line, caption_font)
            if rtl:
                _draw_line(draw, 0, y, line, caption_font, WHITE, rtl=True,
                           right_edge=(WIDTH + int(width)) // 2)
            else:
                draw.text(((WIDTH - width) / 2, y), line, font=caption_font, fill=WHITE)
            y += 34
    elif not example:
        footer_font = _font(18, arabic=detect_language(lesson_title) == "ar")
        label, _ = _trim_to_lines(draw, lesson_title, footer_font, 900, 1)
        if label:
            _draw_line(draw, 64, HEIGHT - 58, label[0], footer_font,
                       (190, 202, 232), rtl=rtl)

    # Static progress base; ffmpeg drawbox animates the fill every frame.
    draw.rectangle([0, HEIGHT - 8, WIDTH, HEIGHT], fill=(255, 255, 255))
    if global_progress > 0:
        draw.rectangle([0, HEIGHT - 8, int(WIDTH * min(1.0, global_progress)), HEIGHT],
                       fill=theme["accent"])
    image.save(out_path, format="PNG")



def render_state_image(
    scene: dict[str, Any],
    state: dict[str, Any],
    index: int,
    total: int,
    lesson_title: str,
    out_path: Path,
    *,
    global_progress: float = 0.0,
    theme: dict[str, Any] | None = None,
) -> None:
    """Still frame of a scene state, rendered by the v3 animator.

    Used for slide export (final state: everything revealed, no ghost
    boxes) and tests. The MP4 itself is rendered frame-by-frame at 60 FPS.
    """

    items = scene_items(scene)
    revealed = int(state.get("revealed") if state.get("revealed") is not None else len(items))
    duration = max(2.0, float(state.get("end") or 2.0))
    caption = str(state.get("caption") or "").strip()
    sentences = ([{"text": caption, "start": 0.0, "end": duration - INTRO_PAD_SECONDS}]
                 if caption else [])
    phase = str(state.get("phase") or "content")
    checkpoint = scene.get("checkpoint") if isinstance(scene.get("checkpoint"), dict) else {}
    pause = None
    if checkpoint:
        if phase == "countdown":
            pause = {"start": 0.5, "end": duration - INTRO_PAD_SECONDS}
        elif phase == "answer":
            pause = {"start": 0.5, "end": 1.0}
        else:
            pause = {"start": duration, "end": duration + 4}
    prepared = {
        "duration": duration + OUTRO_PAD_SECONDS,
        "audio_duration": duration,
        "sentences": sentences,
        "words": [],
        "checkpoint_pause": pause,
    }
    animator = SceneAnimator(
        scene, prepared, index, total, lesson_title,
        global_offset=global_progress * 100, total_duration=100)
    # Force the requested reveal count regardless of word sync.
    animator.reveals = [
        INTRO_PAD_SECONDS if i < revealed else duration + 10
        for i in range(len(items))
    ]
    if checkpoint and phase in {"countdown", "answer"}:
        animator.reveals = [INTRO_PAD_SECONDS] * len(items)
    frame_time = duration - 0.1 if phase != "question" else INTRO_PAD_SECONDS + 0.8
    if state.get("countdown"):
        frame_time = INTRO_PAD_SECONDS + 0.6
    animator.render_frame(frame_time).save(out_path, format="PNG")


def _page_items(items: list[str], state: dict[str, Any], kind: str) -> tuple[list[tuple[int, str]], int]:
    page_size = _PAGE_SIZES.get(kind, 5)
    active = max(0, int(state.get("active") or 0))
    page = active // page_size if items else 0
    start = page * page_size
    return list(enumerate(items[start:start + page_size], start=start)), page


def _number_badge(draw, x: int, y: int, number: int, *, active: bool, done: bool) -> None:
    theme = _theme()
    fill = theme["accent"] if active else (theme["primary"] if done else (203, 213, 232))
    draw.ellipse([x, y, x + 40, y + 40], fill=fill)
    font = _font(20, bold=True)
    text = str(number)
    width = _text_width(draw, text, font)
    draw.text((x + (40 - width) / 2, y + 8), text, font=font,
              fill=(16, 20, 36) if active else WHITE)


def _render_bullets(image, draw, scene, items, state, rtl, top, bottom, *, summary=False) -> None:
    theme = _theme()
    if not items:
        visual = str(scene.get("visual") or "").strip()
        if visual and not isinstance(scene.get("visual"), dict):
            _shadowed_card(image, [64, top, WIDTH - 64, bottom], fill=theme["card"], radius=20)
            draw = _redraw(image)
            _draw_wrapped(draw, visual, _font(30), theme["ink"], x=100, y=top + 36,
                          max_width=WIDTH - 220, line_height=44, max_lines=5, rtl=rtl)
        return
    page_items, page = _page_items(items, state, "summary" if summary else "bullets")
    row_h = min(84, max(58, (bottom - top) // max(1, len(page_items))))
    y = top
    for index, item in page_items:
        status = _item_state(index, state)
        offset, _alpha = _anim_offset(state, index, rtl)
        box = [64 + offset, y, WIDTH - 64 + offset, y + row_h - 14]
        if status == "future":
            y += row_h  # never an empty ghost box
            continue
        fill = theme["card"] if status == "active" else _mix(theme["card"], theme["bg"][1], 0.07)
        _shadowed_card(image, box, fill=fill, radius=16,
                       outline=theme["accent"] if status == "active" else None,
                       width=3 if status == "active" else 1)
        draw = _redraw(image)
        if status == "active":
            bar_x = box[2] - 12 if rtl else box[0]
            draw.rectangle([bar_x, box[1] + 10, bar_x + 12, box[3] - 10],
                           fill=theme["accent"])
        badge_x = box[2] - 64 if rtl else box[0] + 24
        if summary:
            draw.ellipse([badge_x, y + 12, badge_x + 40, y + 52], fill=GREEN)
            draw.line([badge_x + 10, y + 32, badge_x + 17, y + 40], fill=WHITE, width=5)
            draw.line([badge_x + 17, y + 40, badge_x + 31, y + 22], fill=WHITE, width=5)
        else:
            _number_badge(draw, badge_x, y + 12, index + 1,
                          active=status == "active", done=status == "done")
        font = _font(27, bold=status == "active")
        _draw_wrapped(draw, item, font, theme["ink"] if status == "active" else _mix(theme["ink"], theme["muted"], 0.45),
                      x=box[0] + 88, y=y + 9, max_width=WIDTH - 300,
                      line_height=34, max_lines=2, rtl=rtl, right_edge=box[2] - 88)
        y += row_h
        if y > bottom - 30:
            break
    if len(items) > _PAGE_SIZES["bullets"]:
        _draw_line(draw, 64, bottom + 8, f"• {page + 1}", _font(18, bold=True), WHITE)


def _redraw(image):
    from PIL import ImageDraw

    return ImageDraw.Draw(image)


def _render_title(image, draw, scene, items, state, rtl, top, bottom) -> None:
    theme = _theme()
    subtitle = str(scene.get("subtitle") or _visual_data(scene).get("subtitle") or "").strip()
    y = top + 6
    if subtitle:
        _draw_wrapped(draw, subtitle, _font(30), (224, 232, 252), x=64, y=y,
                      max_width=WIDTH - 200, line_height=42, max_lines=2, rtl=rtl)
        y += 96
    for index, item in enumerate(items[:4]):
        status = _item_state(index, state)
        offset, _alpha = _anim_offset(state, index, rtl)
        box = [64 + offset, y, WIDTH - 64 + offset, y + 62]
        if status == "future":
            pass  # never an empty ghost box
        else:
            _shadowed_card(image, box, fill=theme["card"], radius=16)
            draw = _redraw(image)
            badge_x = box[2] - 64 if rtl else box[0] + 24
            _number_badge(draw, badge_x, y + 11, index + 1,
                          active=status == "active", done=status == "done")
            _draw_wrapped(draw, item, _font(27, bold=status == "active"), theme["ink"],
                          x=box[0] + 88, y=y + 15, max_width=WIDTH - 300,
                          line_height=36, max_lines=1, rtl=rtl, right_edge=box[2] - 88)
        y += 78
        if y > bottom - 40:
            break


def _render_steps(image, draw, items, state, rtl, top, bottom, *, flow=False) -> None:
    theme = _theme()
    page_items, _page = _page_items(items, state, "flow" if flow else "steps")
    row_h = min(92, max(66, (bottom - top) // max(1, len(page_items))))
    y = top
    for position, (index, item) in enumerate(page_items):
        status = _item_state(index, state)
        offset, _alpha = _anim_offset(state, index, rtl)
        box = [120 + offset, y, WIDTH - 120 + offset, y + row_h - 26]
        fill = (theme["primary"] if status == "active"
                else theme["card"] if status == "done" else theme["bg"][1])
        _shadowed_card(image, box, fill=fill, radius=18,
                       outline=theme["accent"] if status == "active" else None,
                       width=3 if status == "active" else 1)
        draw = _redraw(image)
        badge_x = box[2] - 66 if rtl else box[0] + 26
        _number_badge(draw, badge_x, y + 12, index + 1,
                      active=status == "active", done=status == "done")
        if status != "future":
            _draw_wrapped(draw, item, _font(28, bold=status == "active"),
                          WHITE if status == "active" else theme["ink"],
                          x=box[0] + 92, y=y + 16, max_width=WIDTH - 460,
                          line_height=36, max_lines=2, rtl=rtl, right_edge=box[2] - 92)
        y += row_h - 26
        if position < len(page_items) - 1:
            arrow = theme["accent"] if status in {"done", "active"} else (255, 255, 255)
            cx = WIDTH // 2
            draw.line([cx, y + 3, cx, y + 17], fill=arrow, width=5)
            draw.polygon([(cx - 9, y + 15), (cx + 9, y + 15), (cx, y + 27)], fill=arrow)
            y += 26
        if y > bottom - 30:
            break


def _render_flow(image, draw, items, state, rtl, top, bottom) -> None:
    """Horizontal pipeline diagram: nodes joined by animated arrows."""

    theme = _theme()
    count = len(items)
    margin, gap = 56, 54
    node_w = (WIDTH - 2 * margin - gap * (count - 1)) // count
    node_h = 190
    y = top + max(0, (bottom - top - node_h) // 2 - 20)
    ordered = list(enumerate(items))
    if rtl:
        ordered = ordered[::-1]
    for position, (index, item) in enumerate(ordered):
        status = _item_state(index, state)
        offset, _alpha = _anim_offset(state, index, rtl)
        x = margin + position * (node_w + gap) + offset
        fill = (theme["primary"] if status == "active"
                else theme["card"] if status == "done" else theme["bg"][1])
        _shadowed_card(image, [x, y, x + node_w, y + node_h], fill=fill, radius=22,
                       outline=theme["accent"] if status == "active" else None,
                       width=4 if status == "active" else 1)
        draw = _redraw(image)
        _number_badge(draw, x + node_w // 2 - 20, y + 22, index + 1,
                      active=status == "active", done=status == "done")
        if status != "future":
            font = _font(26, bold=status == "active")
            lines, _ = _trim_to_lines(draw, item, font, node_w - 36, 3)
            ly = y + 84
            for line in lines:
                width = _text_width(draw, line, font)
                _draw_line(draw, int(x + (node_w - width) / 2), ly, line, font,
                           WHITE if status == "active" else theme["ink"], rtl=rtl,
                           right_edge=int(x + (node_w + width) / 2))
                ly += 34
        if position < count - 1:
            ax = x + node_w + 8
            ay = y + node_h // 2
            color = theme["accent"] if status in {"done", "active"} else (255, 255, 255)
            draw.line([ax, ay, ax + gap - 22, ay], fill=color, width=6)
            draw.polygon([(ax + gap - 24, ay - 11), (ax + gap - 24, ay + 11),
                          (ax + gap - 6, ay)], fill=color)


def _render_equation(image, draw, equation: str, state, top, bottom) -> None:
    theme = _theme()
    tokens = [token for token in re.split(r"(\s*(?:=|\+|-|×|÷|/)\s*)", equation) if token.strip()]
    if not tokens:
        tokens = [equation]
    font = _font(58, bold=True)
    while len(tokens) > 1 and sum(_text_width(draw, token, font) for token in tokens) > WIDTH - 260 and font.size > 30:
        font = _font(font.size - 6, bold=True)
    total_width = sum(_text_width(draw, token, font) for token in tokens)
    card_y = (top + bottom) // 2 - 96
    _shadowed_card(image, [90, card_y, WIDTH - 90, card_y + 192], fill=theme["card"], radius=26)
    draw = _redraw(image)
    draw.rectangle([90, card_y, WIDTH - 90, card_y + 12], fill=theme["accent"])
    x = (WIDTH - total_width) / 2
    y = card_y + 62
    progress = float(state.get("progress") if state.get("progress") is not None else 1.0)
    active_token = min(len(tokens) - 1, int(progress * len(tokens)))
    for token_index, token in enumerate(tokens):
        width = _text_width(draw, token, font)
        if token_index == active_token:
            draw.rounded_rectangle([x - 10, y - 8, x + width + 10, y + 76], radius=14,
                                   fill=theme["accent"])
        draw.text((x, y), token, font=font,
                  fill=(16, 20, 36) if token_index == active_token else theme["ink"])
        x += width


def _render_code(image, draw, items, state, top, bottom) -> None:
    theme = _theme()
    page_items, _page = _page_items(items, state, "code")
    _shadowed_card(image, [64, top, WIDTH - 64, bottom], fill=(13, 18, 36), radius=20)
    draw = _redraw(image)
    for dot, color in enumerate(((248, 113, 113), (251, 191, 36), (52, 211, 153))):
        cx = 96 + dot * 34
        draw.ellipse([cx, top + 18, cx + 18, top + 36], fill=color)
    draw.rectangle([64, top + 52, WIDTH - 64, top + 54], fill=(44, 56, 92))
    font = _font(24, mono=True)
    y = top + 70
    for index, line in page_items:
        status = _item_state(index, state)
        if status == "active":
            draw.rounded_rectangle([82, y - 4, WIDTH - 82, y + 34], radius=8,
                                   fill=_mix((13, 18, 36), theme["primary"], 0.45))
            draw.rectangle([82, y - 4, 90, y + 34], fill=theme["accent"])
        draw.text((100, y), str(index + 1).rjust(2), font=font, fill=(110, 128, 170))
        fill = WHITE if status == "active" else ((170, 190, 230) if status == "done" else (90, 104, 140))
        draw.text((158, y), line[:84], font=font, fill=fill)
        y += 38
        if y > bottom - 34:
            break


def _render_table(image, draw, items, state, rtl, top, bottom) -> None:
    theme = _theme()
    page_items, _page = _page_items(items, state, "table")
    rows = [[cell.strip() for cell in item.split("|")] for _index, item in page_items]
    columns = max((len(row) for row in rows), default=1)
    table_x, table_width = 72, WIDTH - 144
    col_width = table_width / columns
    row_h = min(64, max(48, (bottom - top) // max(1, len(rows))))
    y = top
    for (index, _item), row in zip(page_items, rows):
        status = _item_state(index, state)
        is_header = index == 0
        offset, _alpha = _anim_offset(state, index, rtl)
        fill = (theme["primary"] if is_header
                else theme["accent"] if status == "active"
                else theme["card"] if status == "done"
                else _mix(theme["card"], theme["bg"][1], 0.25))
        _shadowed_card(image, [table_x + offset, y, table_x + table_width + offset, y + row_h - 8],
                       fill=fill, radius=12)
        draw = _redraw(image)
        if status != "future" or is_header:
            for col, cell in enumerate(row):
                cell_x = int(table_x + offset + col * col_width) + 18
                text_fill = WHITE if is_header else (
                    (16, 20, 36) if status == "active" else theme["ink"])
                _draw_wrapped(draw, cell, _font(24, bold=is_header or status == "active"),
                              text_fill, x=cell_x, y=y + 12,
                              max_width=int(col_width) - 32, line_height=30, max_lines=1,
                              rtl=rtl,
                              right_edge=int(table_x + offset + (col + 1) * col_width) - 18)
        y += row_h
        if y > bottom - 30:
            break


def _render_checkpoint(image, draw, checkpoint, options, state, rtl, top, bottom) -> None:
    theme = _theme()
    phase = str(state.get("phase") or "question")
    question = str(checkpoint.get("question") or "").strip()
    label = {"question": "CHECKPOINT — THINK", "countdown": "PAUSE AND THINK",
             "answer": "ANSWER"}.get(phase, "CHECKPOINT")
    if rtl:
        label = {"question": "نقطة تحقق — فكّر", "countdown": "توقف وفكّر",
                 "answer": "الإجابة"}.get(phase, label)
    draw.rounded_rectangle([64, top, 64 + 380, top + 44], radius=22,
                           fill=AMBER if phase != "answer" else GREEN)
    _draw_line(draw, 90, top + 9, label, _font(20, bold=True), WHITE, rtl=False)
    y = _draw_wrapped(draw, question, _font(36, bold=True), WHITE, x=64, y=top + 62,
                      max_width=WIDTH - 300, line_height=46, max_lines=3, rtl=rtl)
    y += 18
    answer = str(checkpoint.get("answer") or "").strip().lower()
    labels = "ABCD"
    badge_colors = theme["accents"]
    for index, option in enumerate(options[:6]):
        is_correct = phase == "answer" and (
            option.strip().lower() == answer or labels[index].lower() == answer)
        offset, _alpha = _anim_offset(state, index, rtl)
        box = [90 + offset, y, WIDTH - 90 + offset, y + 56]
        fill = (220, 252, 231) if is_correct else theme["card"]
        _shadowed_card(image, box, fill=fill, radius=16,
                       outline=GREEN if is_correct else None, width=3 if is_correct else 1)
        draw = _redraw(image)
        badge_x = box[2] - 62 if rtl else box[0] + 22
        draw.ellipse([badge_x, y + 10, badge_x + 38, y + 48],
                     fill=GREEN if is_correct else badge_colors[index % len(badge_colors)])
        draw.text((badge_x + 12, y + 16), labels[index], font=_font(19, bold=True),
                  fill=(16, 20, 36))
        _draw_wrapped(draw, option, _font(27, bold=is_correct), theme["ink"],
                      x=box[0] + 84, y=y + 13, max_width=WIDTH - 380,
                      line_height=34, max_lines=1, rtl=rtl, right_edge=box[2] - 84)
        if is_correct:
            check_x = box[2] - 58 if not rtl else box[0] + 24
            draw.line([check_x, y + 30, check_x + 10, y + 40], fill=GREEN, width=5)
            draw.line([check_x + 10, y + 40, check_x + 28, y + 16], fill=GREEN, width=5)
        y += 68
        if y > bottom - 70:
            break
    if phase == "countdown" and state.get("countdown"):
        countdown = str(state["countdown"])
        cx, cy, radius = WIDTH - 140, top + 96, 56
        draw.ellipse([cx - radius, cy - radius, cx + radius, cy + radius], fill=(8, 10, 24))
        total_pause = max(1.0, float(checkpoint.get("pause_seconds") or DEFAULT_CHECKPOINT_PAUSE_SECONDS))
        sweep = 360 * min(1.0, float(countdown) / total_pause)
        draw.arc([cx - radius + 6, cy - radius + 6, cx + radius - 6, cy + radius - 6],
                 start=-90, end=-90 + sweep, fill=theme["accent"], width=8)
        font = _font(52, bold=True)
        width = _text_width(draw, countdown, font)
        draw.text((cx - width / 2, cy - 34), countdown, font=font, fill=WHITE)
    if phase == "answer":
        explanation = str(checkpoint.get("explanation") or "").strip()
        if explanation and y < bottom - 20:
            _draw_wrapped(draw, explanation, _font(24), (224, 232, 252), x=90, y=y + 4,
                          max_width=WIDTH - 220, line_height=32, max_lines=2, rtl=rtl)


# ---------------------------------------------------------------------------
# Video v3: true 60 FPS frame animator (cached sprites + per-frame composite)
# ---------------------------------------------------------------------------

import functools as _functools
import random as _random
import time as _time

REVEAL_SECONDS = 0.55


@_functools.lru_cache(maxsize=64)
def _cached_font(size: int, bold: bool, mono: bool, arabic: bool):
    return _font(size, bold=bold, mono=mono, arabic=arabic)


def _ease_out_cubic(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


def _ease_out_back(x: float) -> float:
    x = max(0.0, min(1.0, x))
    c = 1.70158
    return 1 + (c + 1) * (x - 1) ** 3 + c * (x - 1) ** 2


class SceneAnimator:
    """Renders any frame of one scene at time t (seconds, scene-relative).

    Static layers (gradient, header, item cards, code window) are
    pre-rendered once as sprites; each frame composites them with eased
    offsets/alpha/scale, drifting particles, karaoke captions and a smooth
    progress bar. Future items are NOT drawn (no empty ghost boxes) — the
    stack reflows smoothly as each item is revealed by the narration.
    """

    def __init__(
        self,
        scene: dict[str, Any],
        prepared: dict[str, Any],
        index: int,
        total: int,
        lesson_title: str,
        *,
        global_offset: float = 0.0,
        total_duration: float = 0.0,
        previous_frame=None,
    ) -> None:
        from PIL import Image, ImageDraw

        self.scene = scene
        self.prepared = prepared
        self.index = index
        self.total = total
        self.lesson_title = lesson_title
        self.global_offset = global_offset
        self.total_duration = total_duration or float(prepared.get("duration") or 1)
        self.previous_frame = previous_frame
        self.duration = float(prepared.get("duration") or 1)
        self.audio_duration = float(prepared.get("audio_duration") or self.duration)
        self.kind = scene_kind(scene)
        self.items = scene_items(scene)
        self.language = detect_language(
            [scene.get("title"), scene.get("narration"), *self.items])
        self.rtl = self.language == "ar"
        _RENDER_ARABIC.set(self.rtl)
        self.theme = theme_for_lesson(lesson_title, index, self.kind)
        _THEME.set(self.theme)
        self.sentences = prepared.get("sentences") or []
        self.words = prepared.get("words") or []
        self.karaoke = karaoke_words(self.sentences, self.words)
        self.reveals = item_reveal_times(
            self.items, self.sentences, self.words, self.audio_duration)
        checkpoint = scene.get("checkpoint") if isinstance(scene.get("checkpoint"), dict) else {}
        self.checkpoint = checkpoint
        self.pause_start = self.pause_end = None
        if checkpoint:
            span = prepared.get("checkpoint_pause") or {}
            if span:
                self.pause_start = INTRO_PAD_SECONDS + float(span["start"])
                self.pause_end = INTRO_PAD_SECONDS + float(span["end"])
            else:
                try:
                    pause = float(checkpoint.get("pause_seconds")
                                  or DEFAULT_CHECKPOINT_PAUSE_SECONDS)
                except (TypeError, ValueError):
                    pause = DEFAULT_CHECKPOINT_PAUSE_SECONDS
                pause = max(2.5, min(10.0, pause))
                self.pause_end = INTRO_PAD_SECONDS + self.audio_duration
                self.pause_start = max(INTRO_PAD_SECONDS, self.pause_end - pause)
            # Options reveal staggered while the question is spoken.
            question_span = max(0.6, self.pause_start - INTRO_PAD_SECONDS)
            self.reveals = [
                INTRO_PAD_SECONDS + question_span * (i + 1) / (len(self.items) + 1)
                for i in range(len(self.items))
            ]
        self.body_top = 262 if scene_keywords(scene, self.items) and self.kind in {
            "bullets", "summary", "title", "steps"} else 222
        self.body_bottom = 566
        self._bg = self._make_background()
        self._header = self._make_header()
        self._particles = self._make_particles()
        self._sprites: dict[tuple[int, str], Any] = {}
        self._caption_layouts: dict[int, list[list[dict[str, Any]]]] = {}
        self._word_sprites: dict[tuple[str, str], Any] = {}
        self._checkpoint_headers: dict[str, Any] = {}
        self.frame_ms_total = 0.0
        self.frames_rendered = 0

    # -- sprite construction -------------------------------------------------

    def _make_background(self):
        from PIL import Image

        top, bottom = self.theme["bg"]
        strip = Image.new("RGB", (1, HEIGHT))
        for y in range(HEIGHT):
            strip.putpixel((0, y), _mix(top, bottom, y / max(1, HEIGHT - 1)))
        return strip.resize((WIDTH, HEIGHT))

    def _make_particles(self) -> list[dict[str, float]]:
        rng = _random.Random(hash((self.lesson_title, self.index)) & 0xFFFFFFFF)
        return [{
            "x": rng.uniform(0, WIDTH), "y": rng.uniform(0, HEIGHT),
            "r": rng.uniform(1.5, 4.5), "speed": rng.uniform(9, 30),
            "drift": rng.uniform(-7, 7), "phase": rng.uniform(0, 6.28),
        } for _ in range(42)]

    def _make_header(self):
        from PIL import Image, ImageDraw

        theme, rtl, kind = self.theme, self.rtl, self.kind
        image = Image.new("RGBA", (WIDTH, 262), (0, 0, 0, 0))
        draw = ImageDraw.Draw(image)
        eyebrow = "درس فيديو تفاعلي" if rtl else "SEMSTER · VIDEO LESSON"
        _draw_line(draw, 64, 30, eyebrow, _cached_font(19, True, False, rtl),
                   theme["accent"], rtl=rtl)
        title = str(self.scene.get("title") or f"Scene {self.index}").strip()
        _draw_wrapped(draw, title, _cached_font(46 if kind == "title" else 40, True, False, rtl),
                      WHITE, x=64, y=62, max_width=WIDTH - 340, line_height=50,
                      max_lines=2, rtl=rtl)
        subtitle = str(self.scene.get("subtitle")
                       or _visual_data(self.scene).get("subtitle") or "").strip()
        if subtitle and kind != "title":
            _draw_wrapped(draw, subtitle, _cached_font(23, False, False, rtl),
                          (214, 224, 248), x=64, y=150, max_width=WIDTH - 340,
                          line_height=30, max_lines=1, rtl=rtl)
        counter = f"{self.index} / {self.total}"
        counter_font = _cached_font(20, True, False, False)
        counter_width = int(_text_width(draw, counter, counter_font))
        pill_x = 64 if rtl else WIDTH - 64 - counter_width - 38
        draw.rounded_rectangle([pill_x, 28, pill_x + counter_width + 38, 68],
                               radius=20, fill=(255, 255, 255, 255))
        draw.text((pill_x + 19, 37), counter, font=counter_font, fill=theme["ink"])
        kind_label = kind.replace("_", " ").upper()
        kind_font = _cached_font(17, True, False, False)
        kind_width = int(_text_width(draw, kind_label, kind_font)) + 30
        kind_x = 64 if rtl else WIDTH - 64 - kind_width
        draw.rounded_rectangle([kind_x, 80, kind_x + kind_width, 114], radius=17,
                               outline=(*theme["accent"], 255), width=2)
        draw.text((kind_x + 15, 87), kind_label, font=kind_font, fill=theme["accent"])
        draw.rectangle([64, 190, 148, 196], fill=(*theme["accent"], 255))
        chips = scene_keywords(self.scene, self.items) if kind in {
            "bullets", "summary", "title", "steps"} else []
        if chips:
            _draw_chips(draw, chips, rtl, 206)
        return image

    def _row_height(self) -> int:
        page = _PAGE_SIZES.get(self.kind, 5)
        count = max(1, min(len(self.items), page))
        return int(min(88, max(58, (self.body_bottom - self.body_top) / count)))

    def _card_sprite(self, index: int, variant: str):
        """Item card sprite (active/done) with shadow, badge and text."""

        key = (index, variant)
        if key in self._sprites:
            return self._sprites[key]
        from PIL import Image, ImageDraw, ImageFilter

        theme, rtl = self.theme, self.rtl
        item = self.items[index]
        active = variant == "active"
        if self.kind == "flow" and len(self.items) <= 4:
            width, height = self._flow_node_size()
        elif self.kind in {"steps"} or (self.kind == "flow"):
            width, height = WIDTH - 240, self._row_height() - 14
        elif self.kind == "checkpoint":
            width, height = WIDTH - 180, 56
        elif self.kind == "table":
            width, height = WIDTH - 144, min(64, max(48, (self.body_bottom - self.body_top)
                                                      // max(1, min(len(self.items), 6)))) - 8
        else:
            width, height = WIDTH - 128, self._row_height() - 14
        pad = 24
        sprite = Image.new("RGBA", (width + pad * 2, height + pad * 2), (0, 0, 0, 0))
        shadow = Image.new("RGBA", sprite.size, (0, 0, 0, 0))
        ImageDraw.Draw(shadow).rounded_rectangle(
            [pad + 3, pad + 8, pad + width + 3, pad + height + 8],
            radius=18, fill=(0, 0, 0, 115))
        sprite.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(7)))
        draw = ImageDraw.Draw(sprite)
        box = [pad, pad, pad + width, pad + height]
        if self.kind == "checkpoint":
            answer = str(self.checkpoint.get("answer") or "").strip().lower()
            correct = variant == "correct"
            fill = (220, 252, 231) if correct else theme["card"]
            draw.rounded_rectangle(box, radius=16, fill=(*fill, 255),
                                   outline=(*GREEN, 255) if correct else None,
                                   width=3 if correct else 1)
            badge_x = box[2] - 62 if rtl else box[0] + 22
            colors = theme["accents"]
            draw.ellipse([badge_x, pad + 9, badge_x + 38, pad + 47],
                         fill=(*(GREEN if correct else colors[index % len(colors)]), 255))
            draw.text((badge_x + 12, pad + 15), "ABCD"[index],
                      font=_cached_font(19, True, False, False), fill=(16, 20, 36))
            _draw_wrapped(draw, item, _cached_font(27, correct, False, rtl), theme["ink"],
                          x=box[0] + 84, y=pad + 13, max_width=width - 200,
                          line_height=34, max_lines=1, rtl=rtl, right_edge=box[2] - 84)
            if correct:
                cx = box[2] - 58 if not rtl else box[0] + 24
                draw.line([cx, pad + 30, cx + 10, pad + 40], fill=GREEN, width=5)
                draw.line([cx + 10, pad + 40, cx + 28, pad + 16], fill=GREEN, width=5)
        elif self.kind == "flow" and len(self.items) <= 4:
            fill = theme["primary"] if active else theme["card"]
            draw.rounded_rectangle(box, radius=22, fill=(*fill, 255),
                                   outline=(*theme["accent"], 255) if active else None,
                                   width=4 if active else 1)
            _number_badge(draw, pad + width // 2 - 20, pad + 22, index + 1,
                          active=active, done=not active)
            font = _cached_font(26, active, False, rtl)
            lines, _ = _trim_to_lines(draw, item, font, width - 36, 3)
            ly = pad + 84
            for line in lines:
                w = _text_width(draw, line, font)
                _draw_line(draw, int(pad + (width - w) / 2), ly, line, font,
                           WHITE if active else theme["ink"], rtl=rtl,
                           right_edge=int(pad + (width + w) / 2))
                ly += 34
        elif self.kind == "table":
            is_header = index == 0
            fill = (theme["primary"] if is_header
                    else theme["accent"] if active else theme["card"])
            draw.rounded_rectangle(box, radius=12, fill=(*fill, 255))
            cells = [c.strip() for c in item.split("|")]
            col_w = width / max(1, len(cells))
            for col, cell in enumerate(cells):
                _draw_wrapped(draw, cell, _cached_font(24, is_header or active, False, rtl),
                              WHITE if is_header else ((16, 20, 36) if active else theme["ink"]),
                              x=int(pad + col * col_w) + 18, y=pad + 12,
                              max_width=int(col_w) - 32, line_height=30, max_lines=1,
                              rtl=rtl, right_edge=int(pad + (col + 1) * col_w) - 18)
        else:
            if self.kind in {"steps", "flow"}:
                fill = theme["primary"] if active else theme["card"]
            else:
                fill = theme["card"] if active else _mix(theme["card"], theme["bg"][1], 0.07)
            draw.rounded_rectangle(box, radius=16, fill=(*fill, 255),
                                   outline=(*theme["accent"], 255) if active else None,
                                   width=3 if active else 1)
            if active and self.kind not in {"steps", "flow"}:
                bar_x = box[2] - 12 if rtl else box[0]
                draw.rectangle([bar_x, box[1] + 10, bar_x + 12, box[3] - 10],
                               fill=(*theme["accent"], 255))
            badge_x = box[2] - 64 if rtl else box[0] + 24
            badge_y = pad + max(8, (height - 40) // 2)
            if self.kind == "summary":
                draw.ellipse([badge_x, badge_y, badge_x + 40, badge_y + 40], fill=(*GREEN, 255))
                draw.line([badge_x + 10, badge_y + 20, badge_x + 17, badge_y + 28],
                          fill=WHITE, width=5)
                draw.line([badge_x + 17, badge_y + 28, badge_x + 31, badge_y + 10],
                          fill=WHITE, width=5)
            else:
                _number_badge(draw, badge_x, badge_y, index + 1,
                              active=active, done=not active)
            text_fill = (WHITE if active and self.kind in {"steps", "flow"}
                         else theme["ink"] if active
                         else _mix(theme["ink"], theme["muted"], 0.45))
            _draw_wrapped(draw, item, _cached_font(27, active, False, rtl), text_fill,
                          x=box[0] + 88, y=pad + max(6, (height - 34) // 2),
                          max_width=width - 190, line_height=34, max_lines=2,
                          rtl=rtl, right_edge=box[2] - 88)
        self._sprites[key] = sprite
        return sprite

    def _flow_node_size(self) -> tuple[int, int]:
        count = max(1, len(self.items))
        margin, gap = 56, 54
        return (WIDTH - 2 * margin - gap * (count - 1)) // count, 190

    # -- per-frame composition ------------------------------------------------

    def _paste(self, image, sprite, x: float, y: float, alpha: float = 1.0,
               scale: float = 1.0) -> None:
        from PIL import Image

        if alpha <= 0.01 or scale <= 0.05:
            return
        piece = sprite
        if scale != 1.0:
            new_size = (max(2, int(sprite.width * scale)),
                        max(2, int(sprite.height * scale)))
            piece = sprite.resize(new_size, Image.LANCZOS)
            x += (sprite.width - piece.width) / 2
            y += (sprite.height - piece.height) / 2
        if alpha < 0.999:
            piece = piece.copy()
            piece.putalpha(piece.getchannel("A").point(
                lambda a: int(a * alpha)))
        image.paste(piece, (int(x), int(y)), piece)

    def _revealed_count(self, t: float) -> int:
        return sum(1 for reveal in self.reveals if reveal <= t)

    def _active_index(self, t: float) -> int:
        revealed = self._revealed_count(t)
        return revealed - 1 if revealed else -1

    def render_frame(self, t: float):
        from PIL import ImageDraw

        started = _time.perf_counter()
        _RENDER_ARABIC.set(self.rtl)
        _THEME.set(self.theme)
        image = self._bg.copy()
        draw = ImageDraw.Draw(image, "RGBA")
        self._draw_background_motion(draw, t)
        # Header slides/fades in over the first half second.
        intro = _ease_out_cubic(t / 0.5)
        self._paste(image, self._header, 0, -26 * (1 - intro), alpha=intro)
        draw = ImageDraw.Draw(image, "RGBA")
        # Scene dots with a pulsing current dot.
        for dot in range(self.total):
            cx = WIDTH // 2 + (dot - (self.total - 1) / 2) * 22
            if dot == self.index - 1:
                radius = 6 + 1.6 * math.sin(t * 4)
                draw.ellipse([cx - radius, 172 - radius, cx + radius, 172 + radius],
                             fill=(*self.theme["accent"], 255))
            else:
                draw.ellipse([cx - 3, 169, cx + 3, 175], fill=(255, 255, 255, 200))
        kind = self.kind
        if kind == "checkpoint" and self.checkpoint:
            self._draw_checkpoint(image, t)
        elif kind == "equation" and self.items:
            self._draw_equation(image, t)
        elif kind == "code" and self.items:
            self._draw_code(image, t)
        elif kind == "flow" and self.items and len(self.items) <= 4:
            self._draw_flow(image, t)
        elif kind == "table" and self.items:
            self._draw_stack(image, t, x=72)
        elif kind in {"steps", "flow"} and self.items:
            self._draw_stack(image, t, x=120, arrows=True)
        elif kind == "title":
            self._draw_title(image, t)
        else:
            self._draw_stack(image, t, x=64)
        self._draw_caption(image, t)
        self._draw_progress(image, t)
        if self.previous_frame is not None and t < 0.4:
            from PIL import Image

            image = Image.blend(self.previous_frame, image, _ease_out_cubic(t / 0.4))
        self.frame_ms_total += (_time.perf_counter() - started) * 1000
        self.frames_rendered += 1
        return image

    @property
    def avg_frame_ms(self) -> float:
        return self.frame_ms_total / max(1, self.frames_rendered)

    def _draw_background_motion(self, draw, t: float) -> None:
        theme = self.theme
        accent = theme["accent"]
        drift = (t * 16) % 180
        for cx, cy, radius, alpha in (
            (WIDTH - 140 + drift * 0.6, 90 - drift * 0.25, 230, 42),
            (70 - drift * 0.4, HEIGHT - 80 + drift * 0.2, 200, 34),
            (WIDTH // 2 + drift * 0.5, HEIGHT + 60, 260, 24),
        ):
            draw.ellipse([cx - radius, cy - radius, cx + radius, cy + radius],
                         fill=(*accent, alpha))
        pattern = theme.get("pattern", 0)
        if pattern == 0:
            for row in range(5):
                for col in range(9):
                    x, y = WIDTH - 300 + col * 30, 190 + row * 30
                    draw.ellipse([x, y, x + 6, y + 6], fill=(255, 255, 255, 46))
        elif pattern == 1:
            for radius in (46, 86, 126, 166):
                cx, cy = WIDTH - 90, HEIGHT - 60
                draw.ellipse([cx - radius, cy - radius, cx + radius, cy + radius],
                             outline=(255, 255, 255, 40), width=3)
        else:
            for offset in range(-2, 7):
                x = WIDTH - 340 + offset * 56 + drift * 0.4
                draw.line([x, 170, x + 130, 330], fill=(255, 255, 255, 26), width=10)
        for particle in self._particles:
            y = (particle["y"] - t * particle["speed"]) % HEIGHT
            x = (particle["x"] + t * particle["drift"]) % WIDTH
            twinkle = 0.45 + 0.55 * abs(math.sin(t * 1.7 + particle["phase"]))
            r = particle["r"]
            draw.ellipse([x - r, y - r, x + r, y + r],
                         fill=(255, 255, 255, int(90 * twinkle)))

    def _draw_stack(self, image, t: float, *, x: int, arrows: bool = False) -> None:
        """Bullets/steps/table: revealed items only, smooth reflow centering."""

        from PIL import ImageDraw

        page_size = _PAGE_SIZES.get(self.kind, 5)
        active = self._active_index(t)
        page = max(0, active) // page_size if self.items else 0
        start_idx = page * page_size
        page_items = list(range(start_idx, min(len(self.items), start_idx + page_size)))
        revealed = [i for i in page_items if self.reveals[i] <= t]
        if self.kind == "table" and page_items and page_items[0] == 0 and 0 not in revealed:
            revealed = [0]  # table header is always visible
        if not revealed:
            self._draw_waiting(image, t)
            return
        row_h = self._row_height() if self.kind != "table" else min(
            64, max(48, (self.body_bottom - self.body_top) // max(1, len(page_items))))
        # Reflow: group is vertically centered; as a new item arrives the
        # whole stack eases to its new center instead of jumping.
        def group_top(count: int) -> float:
            height = count * row_h
            return self.body_top + max(0.0, (self.body_bottom - self.body_top - height) / 2)

        # Table header (index 0) is always visible, so at scene start it may be
        # the only revealed item and the generator below would be empty.
        last_reveal = max(
            (self.reveals[i] for i in revealed if i != 0 or self.kind != "table"),
            default=0.0,
        )
        anim = _ease_out_cubic((t - last_reveal) / REVEAL_SECONDS)
        top = group_top(len(revealed) - 1) + (group_top(len(revealed))
                                              - group_top(len(revealed) - 1)) * anim \
            if len(revealed) > 1 else group_top(1)
        draw = ImageDraw.Draw(image, "RGBA")
        for position, index in enumerate(revealed):
            is_active = index == active
            sprite = self._card_sprite(index, "active" if is_active else "done")
            y = top + position * row_h - 24  # sprite pad
            age = t - self.reveals[index]
            if index == revealed[-1] and age < REVEAL_SECONDS and not (
                    self.kind == "table" and index == 0):
                progress = _ease_out_back(age / REVEAL_SECONDS)
                offset_x = (1 - _ease_out_cubic(age / REVEAL_SECONDS)) * (90 if self.rtl else -90)
                self._paste(image, sprite, x - 24 + offset_x, y,
                            alpha=min(1.0, age / 0.3), scale=0.92 + 0.08 * progress)
            else:
                self._paste(image, sprite, x - 24, y)
            if is_active:
                pulse = 0.55 + 0.45 * math.sin(t * 5)
                draw = ImageDraw.Draw(image, "RGBA")
                draw.rounded_rectangle(
                    [x - 3, y + 21, x + sprite.width - 45, y + sprite.height - 27],
                    radius=18, outline=(*self.theme["accent"], int(150 * pulse)), width=3)
            if arrows and position < len(revealed) - 1:
                cx = WIDTH // 2
                ay = top + (position + 1) * row_h - 14
                draw = ImageDraw.Draw(image, "RGBA")
                draw.line([cx, ay, cx, ay + 12], fill=(*self.theme["accent"], 255), width=5)
                draw.polygon([(cx - 9, ay + 10), (cx + 9, ay + 10), (cx, ay + 22)],
                             fill=(*self.theme["accent"], 255))

    def _draw_waiting(self, image, t: float) -> None:
        """Before first reveal: animated dots, never empty boxes."""

        from PIL import ImageDraw

        draw = ImageDraw.Draw(image, "RGBA")
        cy = (self.body_top + self.body_bottom) // 2
        for i in range(3):
            bounce = abs(math.sin(t * 4 + i * 0.7)) * 16
            cx = WIDTH // 2 + (i - 1) * 44
            draw.ellipse([cx - 11, cy - bounce - 11, cx + 11, cy - bounce + 11],
                         fill=(*self.theme["accent"], 230))

    def _draw_title(self, image, t: float) -> None:
        from PIL import ImageDraw

        subtitle = str(self.scene.get("subtitle")
                       or _visual_data(self.scene).get("subtitle") or "").strip()
        y = self.body_top + 6
        if subtitle:
            draw = ImageDraw.Draw(image, "RGBA")
            alpha = int(255 * _ease_out_cubic((t - 0.25) / 0.5))
            _draw_wrapped(draw, subtitle, _cached_font(30, False, False, self.rtl),
                          (224, 232, 252, alpha), x=64, y=y, max_width=WIDTH - 200,
                          line_height=42, max_lines=2, rtl=self.rtl)
            y += 96
        # Objectives stack with the same reflow as bullets, below subtitle.
        saved_top = self.body_top
        self.body_top = y
        try:
            self._draw_stack(image, t, x=64)
        finally:
            self.body_top = saved_top

    def _draw_flow(self, image, t: float) -> None:
        from PIL import ImageDraw

        count = len(self.items)
        margin, gap = 56, 54
        node_w, node_h = self._flow_node_size()
        y = self.body_top + max(0, (self.body_bottom - self.body_top - node_h) // 2 - 20)
        ordered = list(enumerate(self.items))
        if self.rtl:
            ordered = ordered[::-1]
        draw = ImageDraw.Draw(image, "RGBA")
        for position, (index, _item) in enumerate(ordered):
            x = margin + position * (node_w + gap)
            if self.reveals[index] > t:
                continue  # node not born yet: nothing drawn, no ghost box
            age = t - self.reveals[index]
            sprite = self._card_sprite(
                index, "active" if index == self._active_index(t) else "done")
            scale = 0.6 + 0.4 * _ease_out_back(age / REVEAL_SECONDS) if age < REVEAL_SECONDS else 1.0
            self._paste(image, sprite, x - 24, y - 24,
                        alpha=min(1.0, age / 0.25), scale=scale)
            if position < count - 1:
                # Arrow draws itself toward the next node as narration moves.
                next_index = ordered[position + 1][0]
                span_start = self.reveals[index] + 0.3
                span_end = max(span_start + 0.2, self.reveals[next_index])
                progress = max(0.0, min(1.0, (t - span_start) / (span_end - span_start)))
                if progress > 0:
                    draw = ImageDraw.Draw(image, "RGBA")
                    ax, ay = x + node_w + 8, y + node_h // 2
                    length = (gap - 22) * _ease_out_cubic(progress)
                    draw.line([ax, ay, ax + length, ay],
                              fill=(*self.theme["accent"], 255), width=6)
                    if progress > 0.85:
                        draw.polygon([(ax + gap - 24, ay - 11), (ax + gap - 24, ay + 11),
                                      (ax + gap - 6, ay)],
                                     fill=(*self.theme["accent"], 255))

    def _draw_equation(self, image, t: float) -> None:
        from PIL import ImageDraw

        equation = self.items[0]
        tokens = [tok for tok in re.split(r"(\s*(?:=|\+|-|×|÷|/)\s*)", equation) if tok.strip()] or [equation]
        draw = ImageDraw.Draw(image, "RGBA")
        font = _cached_font(58, True, False, False)
        while len(tokens) > 1 and sum(_text_width(draw, tok, font) for tok in tokens) > WIDTH - 260 and font.size > 30:
            font = _cached_font(font.size - 6, True, False, False)
        widths = [_text_width(draw, tok, font) for tok in tokens]
        total_width = sum(widths)
        card_y = (self.body_top + self.body_bottom) // 2 - 96
        pop = _ease_out_back(t / 0.6)
        card_w = (WIDTH - 180) * (0.9 + 0.1 * pop)
        card_x = (WIDTH - card_w) / 2
        draw.rounded_rectangle([card_x, card_y + 8, card_x + card_w, card_y + 200],
                               radius=26, fill=(0, 0, 0, 90))
        draw.rounded_rectangle([card_x, card_y, card_x + card_w, card_y + 192],
                               radius=26, fill=(*self.theme["card"], 255))
        draw.rectangle([card_x, card_y, card_x + card_w, card_y + 12],
                       fill=(*self.theme["accent"], 255))
        # Highlight glides token to token with narration progress.
        progress = max(0.0, min(1.0, (t - INTRO_PAD_SECONDS) / max(0.1, self.audio_duration)))
        exact = progress * len(tokens)
        active = min(len(tokens) - 1, int(exact))
        frac = exact - active
        positions = []
        x = (WIDTH - total_width) / 2
        for width in widths:
            positions.append(x)
            x += width
        highlight_x = positions[active]
        if active + 1 < len(tokens) and frac > 0.75:
            blend = _ease_out_cubic((frac - 0.75) / 0.25)
            highlight_x += (positions[active + 1] - positions[active]) * blend
        pulse = 0.8 + 0.2 * math.sin(t * 5)
        draw.rounded_rectangle(
            [highlight_x - 10, card_y + 54, highlight_x + widths[active] + 10, card_y + 138],
            radius=14, fill=(*self.theme["accent"], int(255 * pulse)))
        y = card_y + 62
        for token, width, tx in zip(tokens, widths, positions):
            draw.text((tx, y), token, font=font, fill=self.theme["ink"])

    def _draw_code(self, image, t: float) -> None:
        from PIL import ImageDraw

        top, bottom = self.body_top, self.body_bottom
        draw = ImageDraw.Draw(image, "RGBA")
        draw.rounded_rectangle([64, top + 8, WIDTH - 64, bottom + 8], radius=20,
                               fill=(0, 0, 0, 90))
        draw.rounded_rectangle([64, top, WIDTH - 64, bottom], radius=20,
                               fill=(13, 18, 36, 255))
        for dot, color in enumerate(((248, 113, 113), (251, 191, 36), (52, 211, 153))):
            cx = 96 + dot * 34
            draw.ellipse([cx, top + 18, cx + 18, top + 36], fill=(*color, 255))
        draw.rectangle([64, top + 52, WIDTH - 64, top + 54], fill=(44, 56, 92, 255))
        font = _cached_font(24, False, True, False)
        page_size = _PAGE_SIZES["code"]
        active = self._active_index(t)
        page = max(0, active) // page_size
        y = top + 70
        for index in range(page * page_size, min(len(self.items), (page + 1) * page_size)):
            if self.reveals[index] > t:
                break  # lines type in; future lines are absent, not ghosted
            age = t - self.reveals[index]
            alpha = int(255 * min(1.0, age / 0.3))
            slide = int((1 - _ease_out_cubic(age / REVEAL_SECONDS)) * 30)
            if index == active:
                pulse = 0.75 + 0.25 * math.sin(t * 5)
                fill = _mix((13, 18, 36), self.theme["primary"], 0.45 * pulse)
                draw.rounded_rectangle([82, y - 4, WIDTH - 82, y + 34], radius=8,
                                       fill=(*fill, 255))
                draw.rectangle([82, y - 4, 90, y + 34],
                               fill=(*self.theme["accent"], 255))
            draw.text((100 + slide, y), str(index + 1).rjust(2), font=font,
                      fill=(110, 128, 170, alpha))
            line = self.items[index][:84]
            # Typewriter: characters appear across the reveal window.
            if age < REVEAL_SECONDS:
                line = line[:max(1, int(len(line) * age / REVEAL_SECONDS))]
            fill = WHITE if index == active else (170, 190, 230)
            draw.text((158 + slide, y), line, font=font, fill=(*fill, alpha))
            if index == active and int(t * 2) % 2 == 0:
                cursor_x = 158 + slide + _text_width(draw, line, font) + 4
                draw.rectangle([cursor_x, y + 2, cursor_x + 10, y + 28],
                               fill=(*self.theme["accent"], 255))
            y += 38
            if y > bottom - 34:
                break

    def _draw_checkpoint(self, image, t: float) -> None:
        from PIL import ImageDraw

        theme, rtl = self.theme, self.rtl
        top, bottom = self.body_top, self.body_bottom
        if self.pause_start is not None and t < self.pause_start:
            phase = "question"
        elif self.pause_end is not None and t < self.pause_end:
            phase = "countdown"
        else:
            phase = "answer"
        label = {"question": "CHECKPOINT — THINK", "countdown": "PAUSE AND THINK",
                 "answer": "ANSWER"}[phase]
        if rtl:
            label = {"question": "نقطة تحقق — فكّر", "countdown": "توقف وفكّر",
                     "answer": "الإجابة"}[phase]
        # Label + question are static per phase: cache as one sprite.
        if phase not in self._checkpoint_headers:
            from PIL import Image
            sprite = Image.new("RGBA", (WIDTH, 220), (0, 0, 0, 0))
            sdraw = ImageDraw.Draw(sprite)
            sdraw.rounded_rectangle([64, 0, 444, 44], radius=22,
                                    fill=(*(AMBER if phase != "answer" else GREEN), 255))
            _draw_line(sdraw, 90, 9, label, _cached_font(20, True, False, rtl),
                       WHITE, rtl=False)
            question = str(self.checkpoint.get("question") or "").strip()
            end_y = _draw_wrapped(sdraw, question,
                                  _cached_font(36, True, False, rtl), WHITE,
                                  x=64, y=62, max_width=WIDTH - 300,
                                  line_height=46, max_lines=3, rtl=rtl)
            self._checkpoint_headers[phase] = (sprite, end_y + 18)
        header_sprite, header_height = self._checkpoint_headers[phase]
        image.paste(header_sprite, (0, top), header_sprite)
        y = top + header_height
        answer = str(self.checkpoint.get("answer") or "").strip().lower()
        for index, option in enumerate(self.items[:6]):
            if self.reveals[index] > t and phase == "question":
                continue
            is_correct = phase == "answer" and (
                option.strip().lower() == answer or "abcd"[index] == answer)
            sprite = self._card_sprite(index, "correct" if is_correct else "done")
            age = t - self.reveals[index]
            offset = (1 - _ease_out_cubic(age / REVEAL_SECONDS)) * (90 if rtl else -90) \
                if age < REVEAL_SECONDS else 0
            scale = 1.0
            if is_correct:
                scale = 1.0 + 0.02 * math.sin(t * 6)  # celebratory pulse
            self._paste(image, sprite, 90 - 24 + offset, y - 24,
                        alpha=min(1.0, max(0.0, age / 0.25)) if phase == "question" else 1.0,
                        scale=scale)
            y += 68
            if y > bottom - 70:
                break
        if phase == "countdown" and self.pause_start is not None and self.pause_end:
            remaining = max(0.0, self.pause_end - t)
            total_pause = max(0.1, self.pause_end - self.pause_start)
            cx, cy, radius = WIDTH - 140, top + 96, 56
            draw = ImageDraw.Draw(image, "RGBA")
            draw.ellipse([cx - radius, cy - radius, cx + radius, cy + radius],
                         fill=(8, 10, 24, 235))
            sweep = 360 * remaining / total_pause
            draw.arc([cx - radius + 6, cy - radius + 6, cx + radius - 6, cy + radius - 6],
                     start=-90, end=-90 + sweep, fill=(*theme["accent"], 255), width=8)
            number = str(max(1, math.ceil(remaining)))
            frac = remaining - math.floor(remaining)
            size = int(52 * (1 + 0.18 * max(0.0, frac - 0.8) / 0.2)) if frac > 0.8 else 52
            font = _cached_font(size, True, False, False)
            width = _text_width(draw, number, font)
            draw.text((cx - width / 2, cy - size * 0.68), number, font=font, fill=WHITE)
        if phase == "answer":
            explanation = str(self.checkpoint.get("explanation") or "").strip()
            if explanation and y < bottom - 20:
                draw = ImageDraw.Draw(image, "RGBA")
                alpha = int(255 * _ease_out_cubic(
                    (t - (self.pause_end or t)) / 0.5))
                _draw_wrapped(draw, explanation, _cached_font(24, False, False, rtl),
                              (224, 232, 252, alpha), x=90, y=y + 4,
                              max_width=WIDTH - 220, line_height=32, max_lines=2, rtl=rtl)

    def _caption_layout(self, sentence_index: int, sentence: dict[str, Any]):
        if sentence_index in self._caption_layouts:
            return self._caption_layouts[sentence_index]
        from PIL import Image, ImageDraw

        probe = ImageDraw.Draw(Image.new("RGB", (8, 8)))
        font = _cached_font(26, True, False, detect_language(sentence["text"]) == "ar")
        lines: list[list[dict[str, Any]]] = [[]]
        width = 0.0
        for word in sentence["words"]:
            word_width = _text_width(probe, word["text"], font)
            if width and width + word_width + 10 > WIDTH - 300:
                if len(lines) >= 2:
                    break
                lines.append([])
                width = 0.0
            lines[-1].append({**word, "width": word_width})
            width += word_width + 10
        self._caption_layouts[sentence_index] = lines
        return lines


    def _word_sprite(self, text: str, variant: str, rtl_caption: bool):
        """Cached caption word (text rendering is the frame hot spot)."""

        key = (text, variant)
        if key in self._word_sprites:
            return self._word_sprites[key]
        from PIL import Image, ImageDraw

        font = _cached_font(26, True, False, rtl_caption)
        probe = ImageDraw.Draw(Image.new("RGB", (8, 8)))
        width = int(_text_width(probe, text, font)) + 4
        sprite = Image.new("RGBA", (width, 40), (0, 0, 0, 0))
        draw = ImageDraw.Draw(sprite)
        fill = {"active": (16, 20, 36), "spoken": WHITE,
                "upcoming": (148, 160, 190)}[variant]
        if rtl_caption:
            try:
                draw.text((2, 2), text, font=font, fill=fill,
                          direction="rtl", language="ar")
            except Exception:
                draw.text((2, 2), text, font=font, fill=fill)
        else:
            draw.text((2, 2), text, font=font, fill=fill)
        self._word_sprites[key] = sprite
        return sprite

    def _draw_caption(self, image, t: float) -> None:
        """Karaoke caption bar: active word accent-highlighted, synced to TTS."""

        from PIL import ImageDraw

        sentence = None
        sentence_index = -1
        for idx, candidate in enumerate(self.karaoke):
            if candidate["start"] - 0.05 <= t < candidate["end"] + SENTENCE_PAUSE_SECONDS:
                sentence, sentence_index = candidate, idx
                break
        if sentence is None:
            example = str(self.scene.get("example")
                          or _visual_data(self.scene).get("example") or "").strip()
            if example and self.kind in {"bullets", "steps", "equation"}:
                draw = ImageDraw.Draw(image, "RGBA")
                box = [64, HEIGHT - 132, WIDTH - 64, HEIGHT - 52]
                draw.rounded_rectangle([box[0] + 3, box[1] + 8, box[2] + 3, box[3] + 8],
                                       radius=16, fill=(0, 0, 0, 90))
                draw.rounded_rectangle(box, radius=16, fill=(255, 255, 255, 255))
                draw.rectangle([box[0], box[1], box[0] + 10, box[3]],
                               fill=(*self.theme["accent"], 255))
                _draw_line(draw, 96, box[1] + 12, "مثال" if self.rtl else "EXAMPLE",
                           _cached_font(18, True, False, self.rtl),
                           self.theme["primary"], rtl=self.rtl)
                _draw_wrapped(draw, example, _cached_font(24, False, False, self.rtl),
                              self.theme["ink"], x=96, y=box[1] + 38,
                              max_width=WIDTH - 220, line_height=32, max_lines=1,
                              rtl=self.rtl)
            return
        lines = self._caption_layout(sentence_index, sentence)
        bar_height = 36 + len(lines) * 34
        bar_top = HEIGHT - 46 - bar_height
        draw = ImageDraw.Draw(image, "RGBA")
        draw.rounded_rectangle([90, bar_top, WIDTH - 90, HEIGHT - 46], radius=18,
                               fill=(8, 10, 24, 242))
        draw.rectangle([90, bar_top, WIDTH - 90, bar_top + 4],
                       fill=(*self.theme["accent"], 255))
        rtl_caption = detect_language(sentence["text"]) == "ar"
        font = _cached_font(26, True, False, rtl_caption)
        y = bar_top + 16
        for line in lines:
            total_width = sum(w["width"] for w in line) + 10 * max(0, len(line) - 1)
            x = (WIDTH + total_width) / 2 if rtl_caption else (WIDTH - total_width) / 2
            for word in line:
                active = word["start"] <= t < word["end"]
                spoken = t >= word["end"]
                if rtl_caption:
                    x -= word["width"]
                    draw_x = x
                    x -= 10
                else:
                    draw_x = x
                    x += word["width"] + 10
                if active:
                    bounce = abs(math.sin(min(1.0, (t - word["start"]) /
                                              max(0.05, word["end"] - word["start"])) * math.pi)) * 3
                    draw.rounded_rectangle(
                        [draw_x - 6, y - 3 - bounce, draw_x + word["width"] + 6, y + 33 - bounce],
                        radius=9, fill=(*self.theme["accent"], 255))
                    variant, draw_y = "active", y - bounce
                elif spoken:
                    variant, draw_y = "spoken", y
                else:
                    variant, draw_y = "upcoming", y
                sprite = self._word_sprite(word["text"], variant, rtl_caption)
                image.paste(sprite, (int(draw_x) - 2, int(draw_y) - 2), sprite)
                draw = ImageDraw.Draw(image, "RGBA")
            y += 34

    def _draw_progress(self, image, t: float) -> None:
        from PIL import ImageDraw

        draw = ImageDraw.Draw(image, "RGBA")
        draw.rectangle([0, HEIGHT - 8, WIDTH, HEIGHT], fill=(255, 255, 255, 90))
        progress = max(0.0, min(1.0, (self.global_offset + t) / max(0.1, self.total_duration)))
        width = int(WIDTH * progress)
        if width:
            draw.rectangle([0, HEIGHT - 8, width, HEIGHT],
                           fill=(*self.theme["accent"], 255))
            draw.ellipse([width - 7, HEIGHT - 15, width + 7, HEIGHT - 1],
                         fill=(*self.theme["accent"], 255))


def encode_scene_video(
    animator: SceneAnimator,
    audio_path: Path,
    out_path: Path,
    *,
    duration_seconds: float,
    cancel_check=None,
) -> dict[str, float]:
    """Pipe true 60 FPS frames to ffmpeg libx264 + synced narration audio.

    Returns measured render stats {frames, avg_frame_ms, wall_seconds}.
    """

    import os
    import threading

    duration = max(0.5, float(duration_seconds))
    frame_count = max(1, int(round(duration * FPS)))
    fade_out_start = max(0.0, duration - 0.4)
    audio_filter = (
        f"[1:a]aresample=48000,adelay={int(INTRO_PAD_SECONDS * 1000)}:all=1,"
        f"apad=whole_dur={duration:.3f},atrim=duration={duration:.3f},"
        f"loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000,"
        f"afade=t=in:st=0:d=0.3,afade=t=out:st={fade_out_start:.3f}:d=0.4[aout]"
    )
    args = [
        _ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{WIDTH}x{HEIGHT}",
        "-r", str(FPS), "-i", "pipe:0",
        "-i", str(audio_path),
        "-filter_complex", audio_filter,
        "-map", "0:v", "-map", "[aout]",
        "-c:v", "libx264", "-preset", "veryfast", "-tune", "animation",
        "-crf", "20", "-profile:v", "high", "-level", "4.2",
        "-pix_fmt", "yuv420p", "-r", str(FPS), "-g", str(FPS * 2),
        "-fps_mode", "cfr",
        "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2",
        "-t", f"{duration:.3f}", "-movflags", "+faststart",
        str(out_path),
    ]
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    stderr_path = out_path.with_suffix(".ffmpeg.log")
    started = _time.perf_counter()
    with open(stderr_path, "wb") as stderr_file:
        process = subprocess.Popen(
            args, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
            stderr=stderr_file, creationflags=creationflags)
        try:
            assert process.stdin is not None
            for frame_index in range(frame_count):
                if cancel_check is not None and frame_index % (FPS * 2) == 0 \
                        and frame_index and cancel_check():
                    process.kill()
                    raise VideoRenderError("Rendering cancelled.")
                frame = animator.render_frame(frame_index / FPS)
                process.stdin.write(frame.tobytes())
            process.stdin.close()
        except BrokenPipeError:
            pass
        return_code = process.wait(timeout=900)
    wall = _time.perf_counter() - started
    if return_code != 0 or not out_path.is_file() or out_path.stat().st_size < 1024:
        detail = ""
        try:
            detail = stderr_path.read_text(encoding="utf-8", errors="ignore")[-400:]
        except OSError:
            pass
        raise VideoRenderError(
            f"The video encoder could not render a scene: {redact(detail.strip())}")
    _safe_unlink(stderr_path)
    return {"frames": frame_count, "avg_frame_ms": round(animator.avg_frame_ms, 2),
            "wall_seconds": round(wall, 2)}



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

    with tempfile.TemporaryDirectory(prefix="semster_video_", ignore_cleanup_errors=True) as tmp:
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
        previous_frame = None
        total = len(scenes)
        render_stats: list[dict[str, float]] = []
        for position, (scene, audio) in enumerate(zip(scenes, prepared), start=1):
            if _job_cancelled(owner_id, job_id):
                return
            animator = SceneAnimator(
                scene, audio, position, total, lesson_title,
                global_offset=cursor, total_duration=total_duration,
                previous_frame=previous_frame,
            )
            segment_path = work_dir / f"scene_{position:02d}.mp4"
            stats = encode_scene_video(
                animator, Path(audio["audio_path"]), segment_path,
                duration_seconds=float(audio["duration"]),
                cancel_check=lambda: _job_cancelled(owner_id, job_id),
            )
            render_stats.append(stats)
            previous_frame = animator.render_frame(
                max(0.0, float(audio["duration"]) - 1 / FPS))
            segment_paths.append(segment_path)
            scene_start, scene_end = cursor, cursor + float(audio["duration"])
            cues = build_captions(audio.get("sentences") or [], scene_start)
            all_cues.extend(cues)
            chapters.append({"title": scene.get("title"), "start": round(scene_start, 3), "end": round(scene_end, 3)})
            checkpoint = scene.get("checkpoint") if isinstance(scene.get("checkpoint"), dict) else None
            if checkpoint and animator.pause_start is not None:
                # Interactive checkpoint for the web player: pause at
                # `time` (start of the think-pause), overlay options,
                # resume after answering. `answer_index` is resolved in
                # Python so the frontend never guesses.
                options = _as_text_list(checkpoint.get("options"), 6)
                answer = str(checkpoint.get("answer") or "").strip()
                answer_index = next(
                    (i for i, option in enumerate(options)
                     if option.strip().lower() == answer.lower()
                     or "abcd"[i] == answer.lower()), None)
                checkpoints.append({
                    "scene_index": position,
                    "question": checkpoint.get("question"),
                    "options": options,
                    "answer": checkpoint.get("answer"),
                    "answer_index": answer_index,
                    "explanation": checkpoint.get("explanation"),
                    "time": round(scene_start + animator.pause_start, 3),
                    "pause_start": round(scene_start + animator.pause_start, 3),
                    "pause_end": round(scene_start + (animator.pause_end or animator.pause_start), 3),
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
                "fps": FPS,
                "frames": stats["frames"],
                "avg_frame_ms": stats["avg_frame_ms"],
                "item_reveal_seconds": [round(scene_start + r, 3) for r in animator.reveals],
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
        note = "Video rendered at 60 FPS with animated word-synced visuals, karaoke captions, interactive checkpoints and natural narration."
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
        "render_stats": {
            "fps": FPS,
            "frames": sum(int(item["frames"]) for item in render_stats),
            "avg_frame_ms": round(
                sum(item["avg_frame_ms"] for item in render_stats)
                / max(1, len(render_stats)), 2),
            "encode_wall_seconds": round(
                sum(item["wall_seconds"] for item in render_stats), 2),
        },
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
