"""Downloadable exports for generated Study Agent artifacts.

Every artifact type (summary, quiz, exam, course recommendations, video
plan) can be downloaded as Markdown, PDF, Word (.docx) or PowerPoint (.pptx).
The Markdown is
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


# --- Word (.docx) and PowerPoint (.pptx) rendering ---------------------------
#
# Both are built from the same generated Markdown document, parsed into
# simple blocks, so every artifact type (quiz, exam, summary, course
# recommendations, video plan) exports consistently. Quiz/exam questions
# become one slide each in PPTX; headings become slides for the rest.

_INLINE_RE = re.compile(
    r"(\*\*[^*]+\*\*|\*[^*\n]+\*|`[^`]+`|\[[^\]]+\]\(https?://[^)\s]+\))")
_LINK_RE = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")
_QUESTION_RE = re.compile(r"^\*\*(\d+)\.\s+(.*?)\*\*\s*(\(.*\))?$")


def _is_arabic(text: str) -> bool:
    return bool(_ARABIC_RE.search(text))


def _plain(text: str) -> str:
    """Markdown inline markup -> plain text (links keep their label)."""

    text = _LINK_RE.sub(r"\1", text)
    return re.sub(r"\*\*([^*]+)\*\*|\*([^*\n]+)\*|`([^`]+)`",
                  lambda m: m.group(1) or m.group(2) or m.group(3), text)


def _parse_blocks(markdown: str) -> list[tuple[str, str]]:
    """Parse our generated Markdown into (kind, text) blocks."""

    blocks: list[tuple[str, str]] = []
    in_code = False
    code: list[str] = []
    for raw in markdown.splitlines():
        line = raw.rstrip()
        if line.strip().startswith("```"):
            if in_code and code:
                blocks.append(("code", "\n".join(code)))
                code = []
            in_code = not in_code
            continue
        if in_code:
            code.append(line)
            continue
        if not line.strip():
            continue
        heading = re.match(r"^(#{1,4})\s+(.*)$", line)
        if heading:
            blocks.append((f"h{min(len(heading.group(1)), 3)}", heading.group(2).strip()))
            continue
        if line.strip() == "---":
            blocks.append(("hr", ""))
            continue
        item = re.match(r"^\s*[-*]\s+(.*)$", line)
        if item:
            blocks.append(("bullet", item.group(1).strip()))
            continue
        blocks.append(("p", line.strip()))
    if code:
        blocks.append(("code", "\n".join(code)))
    return blocks


def _docx_rtl(paragraph: Any, text: str) -> None:
    """Mark a Word paragraph right-to-left when it contains Arabic."""

    if not _is_arabic(text):
        return
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml.ns import qn

    paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p_pr = paragraph._p.get_or_add_pPr()
    bidi = p_pr.makeelement(qn("w:bidi"), {})
    p_pr.append(bidi)
    for run in paragraph.runs:
        r_pr = run._r.get_or_add_rPr()
        r_pr.append(r_pr.makeelement(qn("w:rtl"), {}))
        fonts = r_pr.find(qn("w:rFonts"))
        if fonts is None:
            fonts = r_pr.makeelement(qn("w:rFonts"), {})
            r_pr.append(fonts)
        fonts.set(qn("w:cs"), "Tahoma")


def _docx_runs(paragraph: Any, text: str) -> None:
    """Add runs honouring **bold**, *italic*, `code` and [label](url)."""

    for part in _INLINE_RE.split(text):
        if not part:
            continue
        link = _LINK_RE.fullmatch(part)
        if link:
            run = paragraph.add_run(f"{link.group(1)} ({link.group(2)})")
            run.font.color.rgb = None
            run.underline = True
        elif part.startswith("**") and part.endswith("**"):
            paragraph.add_run(part[2:-2]).bold = True
        elif part.startswith("*") and part.endswith("*"):
            paragraph.add_run(part[1:-1]).italic = True
        elif part.startswith("`") and part.endswith("`"):
            run = paragraph.add_run(part[1:-1])
            run.font.name = "Consolas"
        else:
            paragraph.add_run(part)


def markdown_to_docx(markdown: str) -> bytes:
    """Render the generated Markdown as a formatted Word document."""

    import io

    from docx import Document
    from docx.shared import Pt, RGBColor

    document = Document()
    style = document.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(11)
    navy = RGBColor(0x1B, 0x3A, 0x6B)
    for name, size in (("Heading 1", 20), ("Heading 2", 15), ("Heading 3", 12.5)):
        heading_style = document.styles[name]
        heading_style.font.color.rgb = navy
        heading_style.font.size = Pt(size)

    footer = document.sections[0].footer.paragraphs[0]
    footer.text = "Generated by SEMSTER Study Assistant."
    for run in footer.runs:
        run.font.size = Pt(8)
        run.font.color.rgb = RGBColor(0x6B, 0x72, 0x80)

    for kind, text in _parse_blocks(markdown):
        if kind == "hr":
            continue
        if kind in {"h1", "h2", "h3"}:
            plain = _plain(text)
            # Answer key / model answers start on their own page.
            if kind == "h2" and re.search(r"answer key|model answers", plain, re.I):
                document.add_page_break()
            paragraph = document.add_heading(level=int(kind[1]))
            _docx_runs(paragraph, text)
            _docx_rtl(paragraph, plain)
        elif kind == "bullet":
            try:
                paragraph = document.add_paragraph(style="List Bullet")
            except KeyError:
                paragraph = document.add_paragraph()
                text = f"• {text}"
            _docx_runs(paragraph, text)
            _docx_rtl(paragraph, _plain(text))
        elif kind == "code":
            for code_line in text.splitlines():
                paragraph = document.add_paragraph()
                run = paragraph.add_run(code_line)
                run.font.name = "Consolas"
                run.font.size = Pt(9)
        else:
            paragraph = document.add_paragraph()
            _docx_runs(paragraph, text)
            _docx_rtl(paragraph, _plain(text))

    stream = io.BytesIO()
    document.save(stream)
    return stream.getvalue()


def _pptx_rtl(paragraph: Any, text: str) -> None:
    """Mark a PowerPoint paragraph right-to-left when it contains Arabic."""

    if not _is_arabic(text):
        return
    from pptx.enum.text import PP_ALIGN

    paragraph.alignment = PP_ALIGN.RIGHT
    paragraph._p.get_or_add_pPr().set("rtl", "1")


def _slide_groups(
    blocks: list[tuple[str, str]],
) -> tuple[str, list[str], list[tuple[str, list[str]]]]:
    """Group blocks into (title, [(slide_title, bullet_lines), ...]).

    Every numbered quiz/exam question gets its own slide (options and the
    answer-key entry ride along as bullets); other content is grouped by
    heading and split when a slide gets crowded.
    """

    title = "Study Agent artifact"
    subtitle: list[str] = []
    slides: list[tuple[str, list[str]]] = []
    current_title: str | None = None
    current: list[str] = []
    section = ""

    def flush() -> None:
        nonlocal current_title, current
        if current_title is not None and (current or current_title):
            slides.append((current_title, current))
        current_title, current = None, []

    def push(line: str) -> None:
        nonlocal current_title, current
        if current_title is None:
            current_title = section or title
        if len(current) >= 8 or sum(len(item) for item in current) > 900:
            slides.append((current_title, current))
            current_title = f"{current_title} (cont.)" if current_title else section
            current = []
        current.append(line)

    for kind, text in blocks:
        if kind == "h1":
            title = _plain(text)
            continue
        if kind == "hr":
            continue
        if kind in {"h2", "h3"}:
            flush()
            section = _plain(text)
            current_title = section
            continue
        question = _QUESTION_RE.match(text) if kind == "p" else None
        if question:
            flush()
            label = f"Question {question.group(1)}"
            if section and re.search(r"answer|model", section, re.I):
                label += " — answer"
            current_title = label
            suffix = f" {question.group(3)}" if question.group(3) else ""
            current = [_plain(question.group(2)) + suffix]
            continue
        if kind == "code":
            for code_line in text.splitlines()[:12]:
                push(code_line)
            continue
        # Preamble (based-on / question count / instructions) belongs on
        # the title slide, not on a near-empty slide of its own.
        if not slides and current_title is None and not section:
            subtitle.append(_plain(text))
            continue
        push(_plain(text))
    flush()
    return title, subtitle, [(t, lines) for t, lines in slides if t or lines]


def markdown_to_pptx(markdown: str) -> bytes:
    """Render the generated Markdown as a 16:9 PowerPoint deck."""

    import io

    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.util import Inches, Pt

    title, subtitle, slides = _slide_groups(_parse_blocks(markdown))
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    navy = RGBColor(0x1B, 0x3A, 0x6B)
    accent = RGBColor(0x2E, 0x6B, 0xD8)
    muted = RGBColor(0x5B, 0x64, 0x72)

    def background(slide: Any, color: RGBColor) -> None:
        fill = slide.background.fill
        fill.solid()
        fill.fore_color.rgb = color

    def textbox(slide: Any, left: float, top: float, width: float, height: float):
        shape = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
        shape.text_frame.word_wrap = True
        return shape.text_frame

    # Title slide.
    slide = prs.slides.add_slide(prs.slide_layouts[6])  # blank
    background(slide, navy)
    frame = textbox(slide, 0.9, 2.2, 11.5, 2.2)
    paragraph = frame.paragraphs[0]
    run = paragraph.add_run()
    run.text = title
    run.font.size = Pt(40)
    run.font.bold = True
    run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
    _pptx_rtl(paragraph, title)
    frame = textbox(slide, 0.9, 4.6, 11.5, 0.8)
    paragraph = frame.paragraphs[0]
    run = paragraph.add_run()
    run.text = " · ".join(subtitle) if subtitle else "SEMSTER Study Assistant"
    run.font.size = Pt(18)
    run.font.color.rgb = RGBColor(0xC7, 0xD7, 0xF2)

    for slide_title, lines in slides:
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        background(slide, RGBColor(0xFF, 0xFF, 0xFF))
        bar = slide.shapes.add_shape(1, Inches(0), Inches(0), Inches(13.333), Inches(0.14))
        bar.fill.solid()
        bar.fill.fore_color.rgb = accent
        bar.line.fill.background()
        frame = textbox(slide, 0.7, 0.45, 11.9, 1.1)
        paragraph = frame.paragraphs[0]
        run = paragraph.add_run()
        run.text = slide_title
        run.font.size = Pt(30)
        run.font.bold = True
        run.font.color.rgb = navy
        _pptx_rtl(paragraph, slide_title)
        frame = textbox(slide, 0.7, 1.7, 11.9, 5.3)
        for index, line in enumerate(lines):
            paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
            paragraph.space_after = Pt(10)
            run = paragraph.add_run()
            run.text = f"•  {line}" if not line.startswith(("Answer:", "Question")) else line
            run.font.size = Pt(20 if len(line) < 140 else 16)
            run.font.color.rgb = muted if line.startswith(("Explanation:", "Marking")) else RGBColor(0x1A, 0x1A, 0x2E)
            if line.startswith("Answer:"):
                run.font.bold = True
                run.font.color.rgb = accent
            _pptx_rtl(paragraph, line)

    stream = io.BytesIO()
    prs.save(stream)
    return stream.getvalue()


def artifact_to_docx(artifact: dict[str, Any], content: str = "") -> bytes:
    return markdown_to_docx(artifact_to_markdown(artifact, content))


def artifact_to_pptx(artifact: dict[str, Any], content: str = "") -> bytes:
    return markdown_to_pptx(artifact_to_markdown(artifact, content))
