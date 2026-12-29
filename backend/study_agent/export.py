"""Downloadable exports for generated Study Agent artifacts.

Every artifact type (summary, quiz, exam, course recommendations, video
plan) can be downloaded as Markdown or as a clean PDF. The Markdown is
built dynamically from the artifact's own structured metadata; the PDF is
rendered from that same content with PyMuPDF's HTML story engine, which
shapes Arabic text correctly when a suitable system font is present.
"""

from __future__ import annotations

import html
import os
import re
from pathlib import Path
from typing import Any

_ARABIC_RE = re.compile(r"[\u0600-\u06FF]")


def _text(value: Any) -> str:
    return " ".join(str(value or "").split()).strip()


def _options(question: dict[str, Any]) -> list[str]:
    raw = question.get("options")
    return [str(option) for option in raw] if isinstance(raw, list) else []


def _answer_text(question: dict[str, Any]) -> str:
    options = _options(question)
    index = question.get("answer_index")
    if isinstance(index, int) and not isinstance(index, bool) and 0 <= index < len(options):
        return options[index]
    return _text(question.get("answer"))


def _question_lines(question: dict[str, Any], number: int, *, answers: bool) -> list[str]:
    marks = question.get("marks")
    suffix = f" ({marks} marks)" if marks not in (None, "") else ""
    lines = [f"**{number}. {_text(question.get('question') or question.get('prompt'))}**{suffix}", ""]
    for letter, option in zip("ABCDEFGH", _options(question)):
        lines.append(f"- {letter}. {option}")
    if _options(question):
        lines.append("")
    if answers:
        answer = _answer_text(question)
        if answer:
            lines.append(f"**Answer:** {answer}")
        explanation = _text(question.get("explanation"))
        if explanation:
            lines.append(f"*Explanation:* {explanation}")
        rubric = _text(question.get("rubric"))
        if rubric:
            lines.append(f"*Marking rubric:* {rubric}")
        lines.append("")
    return lines


def artifact_to_markdown(artifact: dict[str, Any], content: str = "") -> str:
    """Render one artifact as a self-contained Markdown document."""

    metadata = artifact.get("metadata") if isinstance(artifact.get("metadata"), dict) else {}
    title = _text(artifact.get("title")) or "Study Agent artifact"
    kind = str(artifact.get("type") or "")
    body = (content or str(metadata.get("content") or "")).strip()
    lines = [f"# {title}", ""]
    file_names = [str(name) for name in metadata.get("file_names") or [] if name]
    if file_names:
        lines.extend([f"*Based on: {', '.join(file_names)}*", ""])

    if kind == "quiz" and isinstance(metadata.get("questions"), list):
        questions = [q for q in metadata["questions"] if isinstance(q, dict)]
        lines.extend([f"*{len(questions)} questions*", ""])
        for number, question in enumerate(questions, start=1):
            lines.extend(_question_lines(question, number, answers=False))
        lines.extend(["---", "", "## Answer key", ""])
        for number, question in enumerate(questions, start=1):
            lines.extend(_question_lines(question, number, answers=True))
    elif kind == "exam" and isinstance(metadata.get("sections"), list):
        if metadata.get("duration_minutes"):
            lines.append(f"*Duration: {metadata['duration_minutes']} minutes*")
        if metadata.get("total_marks") is not None:
            lines.append(f"*Total marks: {metadata['total_marks']}*")
        if metadata.get("instructions"):
            lines.extend(["", f"**Instructions:** {_text(metadata['instructions'])}"])
        lines.append("")
        number = 0
        answer_lines: list[str] = []
        for section in metadata["sections"]:
            if not isinstance(section, dict):
                continue
            heading = _text(section.get("title")) or "Section"
            marks = section.get("marks")
            lines.extend([f"## {heading}" + (f" ({marks} marks)" if marks is not None else ""), ""])
            answer_lines.extend([f"### {heading}", ""])
            for question in section.get("questions") or []:
                if not isinstance(question, dict):
                    continue
                number += 1
                lines.extend(_question_lines(question, number, answers=False))
                answer_lines.extend(_question_lines(question, number, answers=True))
        lines.extend(["---", "", "## Model answers & marking rubric", "", *answer_lines])
    elif kind in {"course_recommendations", "course_search"} and body:
        lines.append(body)
    elif kind == "video_plan" and isinstance(metadata.get("scenes"), list):
        if metadata.get("duration_minutes"):
            lines.extend([f"*Planned duration: {metadata['duration_minutes']} minutes*", ""])
        for scene in metadata["scenes"]:
            if not isinstance(scene, dict):
                continue
            lines.extend([f"## Scene {scene.get('index', '')}: {_text(scene.get('title'))}", ""])
            visual = scene.get("visual")
            if isinstance(visual, dict):
                items = visual.get("items") or []
                visual = " → ".join(str(item) for item in items) if items else str(visual.get("type") or "")
            if visual:
                lines.extend([f"**Visual:** {_text(visual)}", ""])
            on_screen = scene.get("on_screen_text") or []
            if on_screen:
                lines.extend([f"- {item}" for item in on_screen] + [""])
            if scene.get("narration"):
                lines.extend([f"**Narration:** {_text(scene['narration'])}", ""])
            checkpoint = scene.get("checkpoint")
            if isinstance(checkpoint, dict) and checkpoint.get("question"):
                lines.extend([f"**Checkpoint:** {_text(checkpoint['question'])}", ""])
                for letter, option in zip("ABCDEFGH", checkpoint.get("options") or []):
                    lines.append(f"- {letter}. {option}")
                if checkpoint.get("answer"):
                    lines.extend(["", f"**Answer:** {_text(checkpoint['answer'])}"])
                lines.append("")
        captions = metadata.get("captions_vtt")
        if isinstance(captions, str) and captions.strip():
            lines.extend(["---", "", "## Captions (WebVTT)", "", "```", captions.strip(), "```", ""])
    elif body:
        lines.append(body)
    else:
        lines.append("*This artifact has no exportable text content.*")

    lines.extend(["", "---", "", "*Generated by SEMSTER Study Assistant.*", ""])
    return "\n".join(lines).strip() + "\n"


def export_filename(artifact: dict[str, Any], extension: str) -> str:
    slug = re.sub(r"[^\w\u0600-\u06FF-]+", "-", _text(artifact.get("title")) or "artifact")
    slug = re.sub(r"-{2,}", "-", slug)
    slug = slug.strip("-")[:70].strip("-") or "artifact"
    return f"{slug}.{extension}"


# --- PDF rendering -----------------------------------------------------------

_FONT_CANDIDATES = (
    # Windows (the student's machine), then Linux, then macOS.
    r"C:\Windows\Fonts\tahoma.ttf",
    r"C:\Windows\Fonts\arial.ttf",
    r"C:\Windows\Fonts\segoeui.ttf",
    "/usr/share/fonts/truetype/noto/NotoKufiArabic-Regular.ttf",
    "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Regular.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "/Library/Fonts/Arial.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
)


def _font_path() -> str | None:
    for candidate in _FONT_CANDIDATES:
        if os.path.isfile(candidate):
            return candidate
    return None


def _inline(text: str) -> str:
    """Escape HTML, then apply the small Markdown subset we generate."""

    escaped = html.escape(text)
    escaped = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", r'<a href="\2">\1</a>', escaped)
    escaped = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", escaped)
    escaped = re.sub(r"(?<!\*)\*([^*\n]+)\*(?!\*)", r"<i>\1</i>", escaped)
    escaped = re.sub(r"`([^`]+)`", r"<code>\1</code>", escaped)
    return escaped


def markdown_to_html(markdown: str) -> str:
    """Convert our generated Markdown to simple, print-friendly HTML."""

    blocks: list[str] = []
    list_items: list[str] = []
    in_code = False
    code_lines: list[str] = []

    def flush_list() -> None:
        if list_items:
            blocks.append("<ul>" + "".join(f"<li>{item}</li>" for item in list_items) + "</ul>")
            list_items.clear()

    for raw_line in markdown.splitlines():
        line = raw_line.rstrip()
        if line.strip().startswith("```"):
            if in_code:
                blocks.append(f"<pre>{html.escape(chr(10).join(code_lines))}</pre>")
                code_lines = []
            in_code = not in_code
            continue
        if in_code:
            code_lines.append(line)
            continue
        if not line.strip():
            flush_list()
            continue
        heading = re.match(r"^(#{1,4})\s+(.*)$", line)
        if heading:
            flush_list()
            level = len(heading.group(1))
            blocks.append(f"<h{level}>{_inline(heading.group(2))}</h{level}>")
            continue
        if line.strip() == "---":
            flush_list()
            blocks.append("<hr/>")
            continue
        item = re.match(r"^\s*[-*]\s+(.*)$", line)
        if item:
            list_items.append(_inline(item.group(1)))
            continue
        flush_list()
        blocks.append(f"<p>{_inline(line.strip())}</p>")
    flush_list()
    if code_lines:
        blocks.append(f"<pre>{html.escape(chr(10).join(code_lines))}</pre>")
    return "\n".join(blocks)


def markdown_to_pdf(markdown: str) -> bytes:
    """Render Markdown to PDF bytes with PyMuPDF (Arabic shaping included)."""

    import pymupdf  # already a backend dependency (document parsing)

    arabic = bool(_ARABIC_RE.search(markdown))
    font = _font_path()
    font_face = ""
    family = "sans-serif"
    archive = None
    if font:
        # PyMuPDF resolves @font-face sources through an archive directory.
        font_face = (
            "@font-face { font-family: study; src: url("
            + Path(font).name
            + "); }"
        )
        family = "study, sans-serif"
        archive = pymupdf.Archive(str(Path(font).parent))
    direction = ' dir="rtl"' if arabic else ""
    document = f"""<html><head><meta charset="utf-8"><style>
{font_face}
body {{ font-family: {family}; font-size: 11pt; line-height: 1.55; color: #1a1a2e; }}
h1 {{ font-size: 20pt; color: #1b3a6b; margin-bottom: 6pt; }}
h2 {{ font-size: 14pt; color: #1b3a6b; border-bottom: 1.5pt solid #d7e3f5;
      padding-bottom: 3pt; margin-top: 16pt; }}
h3 {{ font-size: 12pt; color: #1b3a6b; margin-top: 12pt; }}
p {{ margin: 4pt 0; }}
ul {{ margin: 4pt 0 8pt 0; }}
li {{ margin: 2pt 0; }}
hr {{ border: none; border-top: 1pt solid #d7e3f5; margin: 14pt 0; }}
a {{ color: #1b5fb4; text-decoration: none; }}
code, pre {{ font-family: monospace; font-size: 9pt; }}
pre {{ white-space: pre-wrap; }}
</style></head><body{direction}>
{markdown_to_html(markdown)}
</body></html>"""

    story = pymupdf.Story(html=document, archive=archive) if archive else pymupdf.Story(html=document)
    import io

    stream = io.BytesIO()
    writer = pymupdf.DocumentWriter(stream)
    page_rect = pymupdf.Rect(0, 0, 595, 842)  # A4
    frame = pymupdf.Rect(48, 48, 547, 794)
    more = 1
    while more:
        device = writer.begin_page(page_rect)
        more, _ = story.place(frame)
        story.draw(device)
        writer.end_page()
    writer.close()
    return stream.getvalue()
