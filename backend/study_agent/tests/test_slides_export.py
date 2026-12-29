"""Tests for themed video slides + PPTX/PDF/PNG slide downloads."""

from __future__ import annotations

import io
import tempfile
import unittest
import zipfile
from pathlib import Path

from backend.study_agent import slides_export, video_render
from backend.study_agent.agents import video as video_agent

METADATA = {
    "title": "Data Structures Masterclass",
    "scenes": [
        {"index": 1, "title": "Data Structures", "kind": "title",
         "subtitle": "How computers organize information",
         "keywords": ["arrays", "trees"],
         "narration": "Welcome to data structures.",
         "visual_data": {"type": "title", "items": ["Arrays", "Stacks", "Trees"]},
         "on_screen_text": ["Arrays", "Stacks", "Trees"]},
        {"index": 2, "title": "How a Stack Works", "kind": "flow",
         "subtitle": "Last in, first out", "example": "Push 5, push 9, pop returns 9",
         "narration": "A stack works last in, first out.",
         "visual_data": {"type": "flow", "items": ["Push", "Top moves", "Pop"]},
         "on_screen_text": ["Push", "Top moves", "Pop"]},
        {"index": 3, "title": "Check Yourself", "kind": "checkpoint",
         "narration": "Which structure is LIFO?",
         "checkpoint": {"question": "Which structure is LIFO?",
                        "options": ["Queue", "Stack"], "answer": "Stack",
                        "explanation": "Most recent item pops first.",
                        "pause_seconds": 5}},
    ],
}


class ThemeTests(unittest.TestCase):
    def test_theme_varies_by_lesson_and_scene_accent_rotates(self) -> None:
        names = {video_render.theme_for_lesson(f"Lesson {i}")["name"] for i in range(30)}
        self.assertGreater(len(names), 3)
        accents = {video_render.theme_for_lesson("Stacks", i)["accent"] for i in range(1, 6)}
        self.assertGreater(len(accents), 2)
        # Deterministic: same lesson + scene -> same theme.
        self.assertEqual(video_render.theme_for_lesson("Stacks", 2),
                         video_render.theme_for_lesson("Stacks", 2))

    def test_animation_micro_states_on_reveal(self) -> None:
        scene = METADATA["scenes"][1]
        prepared = {"duration": 20.0, "audio_duration": 18.0,
                    "sentences": [{"start": i * 6, "end": i * 6 + 5, "text": "s"}
                                  for i in range(3)]}
        states = video_render.build_scene_states(scene, prepared)
        anim = [s["anim_progress"] for s in states if s.get("anim_progress")]
        self.assertIn(0.25, anim)
        self.assertIn(1.0, anim)
        self.assertAlmostEqual(sum(s["duration"] for s in states), 20.0, delta=0.05)
        self.assertLessEqual(len(states), 90)

    def test_rich_scene_fields_survive_normalization(self) -> None:
        scenes = video_agent._normalize_scenes([{
            "title": "Stacks", "kind": "bullets", "spoken_text": "Stacks are LIFO.",
            "subtitle": "Last in, first out", "keywords": ["LIFO", "push"],
            "example": "Push 5, pop 5",
            "visual": {"type": "bullets", "items": ["LIFO", "O(1)"]},
        }])
        self.assertEqual(scenes[0]["subtitle"], "Last in, first out")
        self.assertEqual(scenes[0]["keywords"], ["LIFO", "push"])
        self.assertEqual(scenes[0]["example"], "Push 5, pop 5")
        self.assertIsInstance(scenes[0]["visual"], str)

    def test_render_frames_en_and_ar(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            for name, scene in (("en", METADATA["scenes"][1]),
                                ("ar", {"title": "هياكل البيانات", "kind": "bullets",
                                        "subtitle": "كيف تنظم الحواسيب المعلومات",
                                        "narration": "أهلا بكم.",
                                        "visual_data": {"type": "bullets",
                                                        "items": ["المصفوفات", "المكدسات"]}})):
                path = Path(tmp) / f"{name}.png"
                video_render.render_slide(scene, 1, 3, METADATA["title"], path)
                self.assertGreater(path.stat().st_size, 10_000)


class SlidesExportTests(unittest.TestCase):
    def test_pptx_deck(self) -> None:
        try:
            import pptx  # noqa: F401
        except ImportError:
            self.skipTest("python-pptx not installed")
        payload = slides_export.build_pptx(METADATA)
        self.assertTrue(payload.startswith(b"PK"))
        from pptx import Presentation

        prs = Presentation(io.BytesIO(payload))
        self.assertEqual(len(prs.slides.__iter__.__self__._sldIdLst), 3)
        texts = " ".join(
            shape.text_frame.text
            for slide in prs.slides for shape in slide.shapes
            if shape.has_text_frame)
        self.assertIn("How a Stack Works", texts)
        self.assertIn("Answer: Stack", texts)

    def test_pdf_and_png_zip(self) -> None:
        try:
            import pymupdf  # noqa: F401
        except ImportError:
            self.skipTest("PyMuPDF not installed")
        pdf = slides_export.build_pdf(METADATA)
        self.assertTrue(pdf.startswith(b"%PDF"))
        import pymupdf

        self.assertEqual(pymupdf.open(stream=pdf, filetype="pdf").page_count, 3)
        archive = zipfile.ZipFile(io.BytesIO(slides_export.build_png_zip(METADATA)))
        self.assertEqual(len(archive.namelist()), 3)
        self.assertTrue(all(name.endswith(".png") for name in archive.namelist()))

    def test_empty_scenes_rejected(self) -> None:
        with self.assertRaises(ValueError):
            slides_export.build_pptx({"title": "x", "scenes": []})


if __name__ == "__main__":
    unittest.main()
