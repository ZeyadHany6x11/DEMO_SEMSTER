"""Downloadable slide decks for video lessons (PPTX / PDF / PNG zip).

The deck is built from the same scene plan the video renderer uses, with
the same per-lesson theme, so the slides match the video. PPTX slides are
editable text (title, subtitle, items, checkpoint options) with the
narration in speaker notes; PDF/PNG use the renderer's final slide frame
per scene, so they look exactly like the video.
"""

from __future__ import annotations

import io
import re
import tempfile
import zipfile
from pathlib import Path
from typing import Any

from . import video_render


def _scenes(metadata: dict[str, Any]) -> list[dict[str, Any]]:
    return video_render._scenes(metadata)


def slides_filename(title: str, extension: str) -> str:
    slug = re.sub(r"[^\w\u0600-\u06FF-]+", "-", title or "lesson-slides")
    slug = re.sub(r"-{2,}", "-", slug).strip("-")[:70].strip("-") or "lesson-slides"
    return f"{slug}-slides.{extension}"


def _rgb(color: tuple[int, int, int]):
    from pptx.dml.color import RGBColor

    return RGBColor(*color)


def build_pptx(metadata: dict[str, Any]) -> bytes:
    """Editable themed deck: one slide per scene, narration in notes."""

    from pptx import Presentation
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.enum.text import PP_ALIGN
    from pptx.util import Inches, Pt

    title = str(metadata.get("title") or "Video lesson")
    scenes = _scenes(metadata)
    if not scenes:
        raise ValueError("This artifact has no scenes to export.")
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    def textbox(slide, x, y, w, h, text, *, size, bold=False, color=(255, 255, 255),
                align=PP_ALIGN.LEFT):
        box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
        frame = box.text_frame
        frame.word_wrap = True
        para = frame.paragraphs[0]
        para.text = text
        para.font.size = Pt(size)
        para.font.bold = bold
        para.font.color.rgb = _rgb(color)
        para.alignment = align
        return box

    for position, scene in enumerate(scenes, start=1):
        kind = video_render.scene_kind(scene)
        theme = video_render.theme_for_lesson(title, position, kind)
        items = video_render.scene_items(scene)
        rtl = video_render.detect_language(
            [scene.get("title"), scene.get("narration"), *items]) == "ar"
        align = PP_ALIGN.RIGHT if rtl else PP_ALIGN.LEFT
        slide = prs.slides.add_slide(blank)
        # Background + accent blob + accent rule (mirrors the video theme).
        bg = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0,
                                    prs.slide_width, prs.slide_height)
        bg.fill.solid()
        bg.fill.fore_color.rgb = _rgb(theme["bg"][0])
        bg.line.fill.background()
        blob = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(11.2), Inches(-1.6),
                                      Inches(3.6), Inches(3.6))
        blob.fill.solid()
        blob.fill.fore_color.rgb = _rgb(theme["bg"][1])
        blob.line.fill.background()
        rule = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.7), Inches(1.72),
                                      Inches(0.9), Inches(0.07))
        rule.fill.solid()
        rule.fill.fore_color.rgb = _rgb(theme["accent"])
        rule.line.fill.background()

        textbox(slide, 0.7, 0.35, 9, 0.4,
                "درس فيديو تفاعلي" if rtl else "SEMSTER · VIDEO LESSON",
                size=13, bold=True, color=theme["accent"], align=align)
        textbox(slide, 0.7, 0.75, 10.5, 1.0, str(scene.get("title") or f"Scene {position}"),
                size=36, bold=True, align=align)
        textbox(slide, 11.9, 0.35, 0.9, 0.4, f"{position} / {len(scenes)}",
                size=14, bold=True, align=PP_ALIGN.RIGHT)
        subtitle = str(scene.get("subtitle") or "").strip()
        y = 1.95
        if subtitle:
            textbox(slide, 0.7, y, 11.5, 0.5, subtitle, size=18,
                    color=(214, 224, 248), align=align)
            y += 0.65
        keywords = video_render.scene_keywords(scene, items)
        if keywords:
            textbox(slide, 0.7, y, 11.5, 0.4, "  ·  ".join(keywords), size=14,
                    bold=True, color=theme["accent"], align=align)
            y += 0.55

        checkpoint = scene.get("checkpoint") if isinstance(scene.get("checkpoint"), dict) else {}
        if kind == "checkpoint" and checkpoint:
            textbox(slide, 0.7, y, 11.9, 0.9, str(checkpoint.get("question") or ""),
                    size=26, bold=True, align=align)
            y += 1.0
            lines = [f"{label}. {option}" for label, option in
                     zip("ABCD", checkpoint.get("options") or [])]
            if checkpoint.get("answer"):
                lines.append(f"Answer: {checkpoint['answer']}")
            if checkpoint.get("explanation"):
                lines.append(str(checkpoint["explanation"]))
        elif kind == "flow" and items:
            lines = ["  →  ".join(items)]
        elif kind == "table" and items:
            lines = items
        else:
            lines = [f"{i}. {item}" if kind in {"steps", "title"} else f"• {item}"
                     for i, item in enumerate(items, start=1)]
        for line in lines[:10]:
            card = slide.shapes.add_shape(
                MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.7), Inches(y),
                Inches(11.93), Inches(0.52))
            card.fill.solid()
            card.fill.fore_color.rgb = _rgb(theme["card"])
            card.line.fill.background()
            textbox(slide, 1.0, y + 0.07, 11.4, 0.42, line, size=19,
                    color=theme["ink"], align=align)
            y += 0.64
            if y > 6.9:
                break
        example = str(scene.get("example") or "").strip()
        if example and y <= 6.6:
            textbox(slide, 0.7, y + 0.08, 11.9, 0.45,
                    f"{'مثال' if rtl else 'Example'}: {example}", size=16,
                    color=theme["accent"], align=align)
        narration = str(scene.get("narration") or scene.get("spoken_text") or "").strip()
        if narration:
            slide.notes_slide.placeholders[1].text = narration

    stream = io.BytesIO()
    prs.save(stream)
    return stream.getvalue()


def _slide_pngs(metadata: dict[str, Any]) -> list[tuple[str, bytes]]:
    title = str(metadata.get("title") or "Video lesson")
    scenes = _scenes(metadata)
    if not scenes:
        raise ValueError("This artifact has no scenes to export.")
    pngs: list[tuple[str, bytes]] = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        for position, scene in enumerate(scenes, start=1):
            path = Path(tmp) / f"slide-{position:02d}.png"
            video_render.render_slide(scene, position, len(scenes), title, path)
            pngs.append((path.name, path.read_bytes()))
    return pngs


def build_pdf(metadata: dict[str, Any]) -> bytes:
    """PDF deck: one full-bleed slide image per page (matches the video)."""

    import pymupdf

    doc = pymupdf.open()
    for _name, png in _slide_pngs(metadata):
        page = doc.new_page(width=1280, height=720)
        page.insert_image(pymupdf.Rect(0, 0, 1280, 720), stream=png)
    stream = io.BytesIO()
    doc.save(stream)
    doc.close()
    return stream.getvalue()


def build_png_zip(metadata: dict[str, Any]) -> bytes:
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, png in _slide_pngs(metadata):
            archive.writestr(name, png)
    return stream.getvalue()


BUILDERS = {
    "pptx": (build_pptx,
             "application/vnd.openxmlformats-officedocument.presentationml.presentation"),
    "pdf": (build_pdf, "application/pdf"),
    "png": (build_png_zip, "application/zip"),
}
