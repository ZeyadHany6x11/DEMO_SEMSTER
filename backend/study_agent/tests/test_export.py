"""Tests for downloadable artifact exports (Markdown/PDF/Word/PPTX)."""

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


class DocxPptxExportTests(unittest.TestCase):
    QUIZ = {"questions": [
        {"question": "ما هي لغة SQL؟", "options": ["لغة استعلام", "لغة تصميم"],
         "answer_index": 0, "explanation": "Structured Query Language."},
        {"question": "2+2?", "options": ["3", "4"], "answer_index": 1},
    ]}

    def test_docx_quiz_reopens_with_questions_and_answer_key(self) -> None:
        try:
            import docx
        except ImportError:
            self.skipTest("python-docx not installed")
        import io

        payload = export.artifact_to_docx(artifact("quiz", self.QUIZ, "Quiz — SQL"))
        self.assertTrue(payload.startswith(b"PK"))
        text = "\n".join(p.text for p in docx.Document(io.BytesIO(payload)).paragraphs)
        self.assertIn("Quiz — SQL", text)
        self.assertIn("ما هي لغة SQL؟", text)
        self.assertIn("Answer key", text)
        self.assertIn("Answer: لغة استعلام", text)

    def test_pptx_quiz_one_slide_per_question_plus_answers(self) -> None:
        try:
            import pptx
        except ImportError:
            self.skipTest("python-pptx not installed")
        import io

        payload = export.artifact_to_pptx(artifact("quiz", self.QUIZ, "Quiz — SQL"))
        self.assertTrue(payload.startswith(b"PK"))
        deck = pptx.Presentation(io.BytesIO(payload))
        texts = ["\n".join(shape.text for shape in slide.shapes if shape.has_text_frame)
                 for slide in deck.slides]
        joined = "\n".join(texts)
        self.assertIn("Quiz — SQL", texts[0])  # title slide
        self.assertIn("Question 1", joined)
        self.assertIn("ما هي لغة SQL؟", joined)
        self.assertIn("Answer: لغة استعلام", joined)
        # title + section + 2 questions + answer-key section + 2 answers
        self.assertGreaterEqual(len(deck.slides), 6)

    def test_docx_and_pptx_summary_and_exam(self) -> None:
        try:
            import docx
            import pptx
        except ImportError:
            self.skipTest("python-docx/python-pptx not installed")
        import io

        summary = artifact("summary", {"content": "## Key ideas\n\n- One\n- Two"},
                           "Summary")
        doc_text = "\n".join(
            p.text for p in docx.Document(io.BytesIO(export.artifact_to_docx(summary))).paragraphs)
        self.assertIn("Key ideas", doc_text)
        deck = pptx.Presentation(io.BytesIO(export.artifact_to_pptx(summary)))
        self.assertGreaterEqual(len(deck.slides), 2)

        exam = artifact("exam", {
            "duration_minutes": 60, "total_marks": 10,
            "instructions": "Answer all questions.",
            "sections": [{"title": "Section A", "marks": 10, "questions": [
                {"question": "Define SQL.", "marks": 10,
                 "answer": "Structured Query Language.", "rubric": "2 marks per point."},
            ]}],
        }, "Midterm Exam")
        exam_text = "\n".join(
            p.text for p in docx.Document(io.BytesIO(export.artifact_to_docx(exam))).paragraphs)
        self.assertIn("Answer all questions.", exam_text)
        self.assertIn("Model answers", exam_text)
        deck = pptx.Presentation(io.BytesIO(export.artifact_to_pptx(exam)))
        joined = "\n".join(shape.text for slide in deck.slides
                            for shape in slide.shapes if shape.has_text_frame)
        self.assertIn("Define SQL.", joined)
        self.assertIn("Structured Query Language.", joined)


if __name__ == "__main__":
    unittest.main()
