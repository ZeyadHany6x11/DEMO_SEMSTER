"""Tests for downloadable artifact exports (Markdown + PDF)."""

from __future__ import annotations

import unittest

from backend.study_agent import export


def artifact(kind: str, metadata: dict, title: str = "Test") -> dict:
    return {"id": "a1", "type": kind, "title": title, "status": "READY",
            "metadata": metadata}


class MarkdownExportTests(unittest.TestCase):
    def test_summary_uses_stored_content(self) -> None:
        md = export.artifact_to_markdown(
            artifact("summary", {"file_names": ["Lecture 3.pdf"],
                                 "content": "## Key ideas\n\n- One\n- Two"},
                     "Summary - Lecture 3.pdf"))
        self.assertIn("# Summary - Lecture 3.pdf", md)
        self.assertIn("Based on: Lecture 3.pdf", md)
        self.assertIn("## Key ideas", md)

    def test_quiz_includes_questions_and_answer_key(self) -> None:
        md = export.artifact_to_markdown(artifact("quiz", {"questions": [
            {"question": "2+2?", "options": ["3", "4"], "answer_index": 1,
             "explanation": "Basic addition."},
        ]}))
        self.assertIn("**1. 2+2?**", md)
        self.assertIn("- B. 4", md)
        self.assertIn("## Answer key", md)
        self.assertIn("**Answer:** 4", md)

    def test_exam_includes_marks_and_model_answers(self) -> None:
        md = export.artifact_to_markdown(artifact("exam", {
            "duration_minutes": 60, "total_marks": 10,
            "instructions": "Answer all questions.",
            "sections": [{"title": "Section A", "marks": 10, "questions": [
                {"question": "Define SQL.", "marks": 10,
                 "answer": "Structured Query Language.", "rubric": "2 marks per point."},
            ]}],
        }))
        self.assertIn("Total marks: 10", md)
        self.assertIn("## Section A (10 marks)", md)
        self.assertIn("## Model answers & marking rubric", md)
        self.assertIn("Structured Query Language.", md)

    def test_video_plan_object_visual_does_not_crash(self) -> None:
        md = export.artifact_to_markdown(artifact("video_plan", {"scenes": [
            {"index": 1, "title": "Intro", "narration": "Hello.",
             "visual": {"type": "flow", "items": ["A", "B"]},
             "on_screen_text": ["A", "B"]},
        ]}))
        self.assertIn("## Scene 1: Intro", md)
        self.assertIn("A → B", md)

    def test_filename_slug(self) -> None:
        self.assertEqual(
            export.export_filename({"title": "Summary - Lecture 3.pdf"}, "pdf"),
            "Summary-Lecture-3-pdf.pdf")


class PdfExportTests(unittest.TestCase):
    def test_pdf_bytes_english_and_arabic(self) -> None:
        try:
            import pymupdf  # noqa: F401
        except ImportError:
            self.skipTest("PyMuPDF not installed")
        pdf = export.markdown_to_pdf("# ملخص\n\nهذا ملخص بالعربي عن قواعد البيانات.\n\n- نقطة أولى\n")
        self.assertTrue(pdf.startswith(b"%PDF"))
        self.assertGreater(len(pdf), 1000)


if __name__ == "__main__":
    unittest.main()
