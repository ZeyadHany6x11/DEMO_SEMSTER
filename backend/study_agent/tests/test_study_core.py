"""Core Study Agent logic tests: embeddings, grading, retrieval, ingestion."""

from __future__ import annotations

import io
import json
import os
import tempfile
import time
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

from backend.study_agent import embeddings, grading, ingestion, llm, orchestrator, retrieval, store
from backend.study_agent.agents import exam, quiz, summarizer
from backend.study_agent.agents.base import AgentContext
from backend.study_agent.agents.tutor import structure_tutor_output


class EmbeddingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.saved = (embeddings._MODEL, embeddings._MODEL_ATTEMPTED, embeddings._FAILED_AT)
        embeddings._MODEL = None
        embeddings._MODEL_ATTEMPTED = False
        embeddings._FAILED_AT = None

    def tearDown(self) -> None:
        embeddings._MODEL, embeddings._MODEL_ATTEMPTED, embeddings._FAILED_AT = self.saved

    def test_use_shared_model_rejects_non_embedding_objects(self) -> None:
        self.assertFalse(embeddings.use_shared_model(object()))
        self.assertFalse(embeddings.use_shared_model(None))
        self.assertIsNone(embeddings._MODEL)
        self.assertFalse(embeddings._MODEL_ATTEMPTED)

    def test_embed_texts_and_query_with_fake_model(self) -> None:
        class Fake:
            def encode(self, texts, normalize_embeddings=True, show_progress_bar=False):
                assert normalize_embeddings is True
                return [[1.0, 0.0] for _ in texts]

        self.assertTrue(embeddings.use_shared_model(Fake()))
        self.assertTrue(embeddings.embeddings_available())
        self.assertEqual(embeddings.embed_texts(["a", "b"]), [[1.0, 0.0], [1.0, 0.0]])
        self.assertEqual(embeddings.embed_query("hello"), [1.0, 0.0])
        self.assertEqual(embeddings.embed_texts([]), [])
        self.assertIsNone(embeddings.embed_query("  "))

    def test_available_never_triggers_load_and_failure_cools_down(self) -> None:
        with patch.object(embeddings, "_load_sentence_transformer") as loader:
            self.assertFalse(embeddings.embeddings_available())
            loader.assert_not_called()
            embeddings._FAILED_AT = time.monotonic()
            self.assertIsNone(embeddings.get_embedding_model())
            loader.assert_not_called()
            # After the cooldown a retry is allowed again.
            embeddings._FAILED_AT = time.monotonic() - embeddings.RETRY_COOLDOWN_SECONDS - 1

            class Fake:
                def encode(self, texts, **kwargs):
                    return [[0.0, 1.0] for _ in texts]

            loader.return_value = Fake()
            self.assertIsNotNone(embeddings.get_embedding_model())
            loader.assert_called_once()
            self.assertTrue(embeddings.embeddings_available())

    def test_encode_failure_returns_none_for_keyword_fallback(self) -> None:
        class Broken:
            def encode(self, texts, **kwargs):
                raise RuntimeError("boom")

        embeddings.use_shared_model(Broken())
        self.assertIsNone(embeddings.embed_texts(["a"]))
        self.assertIsNone(embeddings.embed_query("a"))


class GradingHoleTests(unittest.TestCase):
    def _quiz(self, questions):
        return {"id": "a1", "metadata": {"questions": questions}}

    def test_mcq_without_answer_key_is_never_correct(self) -> None:
        artifact = self._quiz(
            [{"id": "q1", "type": "multiple_choice", "options": ["A", "B"], "answer_index": None, "answer": ""}]
        )
        for answer in (0, 1, "A", "B"):
            result = grading.grade_quiz(artifact, {"q1": answer})
            self.assertEqual(result["correct"], 0, answer)

    def test_text_only_key_grades_index_and_letter_answers(self) -> None:
        artifact = self._quiz(
            [{"id": "q1", "type": "multiple_choice", "options": ["Paris", "London"], "answer_index": None, "answer": "B"}]
        )
        self.assertEqual(grading.grade_quiz(artifact, {"q1": 1})["correct"], 1)
        self.assertEqual(grading.grade_quiz(artifact, {"q1": 0})["correct"], 0)
        self.assertEqual(grading.grade_quiz(artifact, {"q1": "London"})["correct"], 1)
        self.assertEqual(grading.grade_quiz(artifact, {"q1": "b"})["correct"], 1)

    def test_option_text_wins_over_letter_and_bool_is_rejected(self) -> None:
        self.assertEqual(grading.resolve_answer_index(["B", "A"], None, "B"), 0)
        self.assertIsNone(grading.resolve_answer_index(["A", "B"], True, None))
        self.assertIsNone(grading.resolve_answer_index(["same", "same"], None, "same"))

    def test_duplicate_question_ids_are_reassigned(self) -> None:
        artifact = self._quiz(
            [
                {"id": "q1", "type": "multiple_choice", "options": ["A", "B"], "answer_index": 0},
                {"id": "q1", "type": "multiple_choice", "options": ["A", "B"], "answer_index": 1},
            ]
        )
        result = grading.grade_quiz(artifact, {"q1": 0})
        ids = [item["id"] for item in result["results"]]
        self.assertEqual(len(set(ids)), 2)

    def test_exam_float_marks_and_computed_totals(self) -> None:
        artifact = {
            "id": "e1",
            "metadata": {
                "sections": [
                    {
                        "title": "A",
                        "marks": 999,
                        "questions": [
                            {"id": "e1", "type": "multiple_choice", "options": ["Paris", "London"],
                             "answer_index": None, "answer": "B", "marks": 2.5},
                            {"id": "e1", "type": "multiple_choice", "options": ["A", "B"],
                             "answer_index": 0, "marks": 1.5},
                        ],
                    }
                ]
            },
        }
        result = grading.evaluate_exam(artifact, {"e1": 1, "q2": 0})
        self.assertEqual(result["total_marks"], 4)
        self.assertEqual(result["awarded_marks"], 4)
        self.assertEqual(result["percent"], 100)


class ExamQuizNormalizationTests(unittest.TestCase):
    def test_exam_section_marks_are_computed_sum(self) -> None:
        sections = exam._normalize_sections(
            [{"title": "A", "marks": 999, "questions": [
                {"prompt": "Pick", "type": "multiple_choice", "options": ["x", "y", "y"],
                 "answer_index": 2, "marks": 2.5},
                {"prompt": "Bad", "type": "multiple_choice", "options": ["only"], "answer_index": 0},
                {"prompt": "No key", "type": "multiple_choice", "options": ["a", "b"], "answer_index": True},
                {"prompt": "Explain", "type": "short_answer", "answer": "Because.", "marks": 7.5},
            ]}]
        )
        self.assertEqual(len(sections), 1)
        self.assertEqual(sections[0]["marks"], 10)
        questions = sections[0]["questions"]
        self.assertEqual(len(questions), 2)
        self.assertEqual(questions[0]["options"], ["x", "y"])
        self.assertEqual(questions[0]["answer_index"], 1)

    def test_quiz_count_words_and_arabic_numerals(self) -> None:
        self.assertEqual(quiz.requested_count("Give me five questions"), 5)
        self.assertEqual(quiz.requested_count("اعطني ٥ أسئلة"), 5)
        self.assertEqual(quiz.requested_count("اعطني خمسة أسئلة"), 5)
        self.assertEqual(quiz.requested_count("Give me 40 questions"), 40)
        self.assertEqual(quiz.MAX_QUESTIONS, 60)
        self.assertEqual(quiz.requested_count("Quiz me"), 4)

    def test_quiz_normalization_letter_key_and_duplicate_options(self) -> None:
        question = quiz._normalize_question(
            {"prompt": "Pick", "type": "multiple_choice", "options": ["x", "y", "y"], "answer": "B"}, 1
        )
        assert question is not None
        self.assertEqual(question["options"], ["x", "y"])
        self.assertEqual(question["answer_index"], 1)
        self.assertIsNone(
            quiz._normalize_question(
                {"prompt": "Bad", "type": "multiple_choice", "options": ["a", "b"], "answer_index": True}, 2
            )
        )


def _row(chunk_id: str, content: str, embedding=None, page: int = 1) -> dict:
    return {
        "id": chunk_id,
        "file_id": "f1",
        "file_name": "notes.pdf",
        "content": content,
        "page_number": page,
        "slide_number": None,
        "sheet_name": None,
        "metadata": {"section": f"S{page}"},
        "embedding": embedding,
    }


class RetrievalTests(unittest.TestCase):
    def test_keyword_scoring_is_token_based_not_substring(self) -> None:
        self.assertEqual(retrieval._keyword_coverage(["art"], "this part is unrelated"), 0.0)
        self.assertEqual(retrieval._keyword_coverage(["art"], "art history basics"), 1.0)

    def test_irrelevant_chunks_return_empty_keyword_only(self) -> None:
        rows = [_row("c1", "Cooking recipes and kitchen tools for beginners.")]
        with patch.object(store, "list_chunks", return_value=rows), patch.object(
            embeddings, "embed_query", return_value=None
        ):
            self.assertEqual(retrieval.search("owner", "gradient descent optimizer", ["f1"]), [])
            hits = retrieval.search("owner", "cooking recipes", ["f1"])
            self.assertEqual([hit.chunk_id for hit in hits], ["c1"])

    def test_semantic_floor_rejects_weak_matches(self) -> None:
        weak = _row("weak", "Unrelated text about cooking.", embedding=[0.3, 0.9539], page=1)
        strong = _row("strong", "Unrelated wording, close vector.", embedding=[0.95, 0.3122], page=2)
        with patch.object(store, "list_chunks", return_value=[weak, strong]), patch.object(
            embeddings, "embed_query", return_value=[1.0, 0.0]
        ):
            hits = retrieval.search("owner", "gradient descent", ["f1"])
        self.assertEqual([hit.chunk_id for hit in hits], ["strong"])

    def test_coverage_search_spreads_across_document(self) -> None:
        rows = [_row(f"c{i}", f"Topic number {i} content.", page=i) for i in range(16)]
        with patch.object(store, "list_chunks", return_value=rows), patch.object(
            embeddings, "embed_query", return_value=None
        ):
            picks = retrieval.coverage_search("owner", "create an exam", ["f1"], top_k=8)
        self.assertEqual(len(picks), 8)
        pages = [pick.page for pick in picks]
        self.assertLess(pages[0], 4)
        self.assertGreater(pages[-1], 12)


class OrchestratorTests(unittest.TestCase):
    def test_agent_runs_exactly_once_on_exception(self) -> None:
        calls = {"count": 0}

        def boom(ctx):
            calls["count"] += 1
            raise RuntimeError("agent failed")

        file = {"id": "f1", "name": "notes.pdf", "status": "READY"}
        with patch.object(store, "get_file", return_value=file), patch.object(
            retrieval, "search", return_value=[]
        ), patch.object(orchestrator, "try_get_study_llm", return_value=None), patch.dict(
            orchestrator.AGENT_RUNNERS, {"tutor": boom}
        ):
            output = orchestrator.run_study_agent(
                owner_id="owner", message="Explain this", file_ids=["f1"]
            )
        self.assertEqual(calls["count"], 1)
        self.assertEqual(output.tool_status, "error")


class IngestionTests(unittest.TestCase):
    def test_oversize_single_token_is_hard_split(self) -> None:
        page = ingestion.ExtractedPage(text="x" * 9999, page_number=1)
        chunks = ingestion.chunk_pages([page], max_chars=1400, overlap=160)
        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(len(chunk.content) <= 1400 for chunk in chunks))

    def test_cp1256_arabic_text_decodes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "notes.txt"
            path.write_bytes("الشبكات العصبية والتعلم العميق".encode("cp1256"))
            pages = ingestion.extract_pages(path, "notes.txt")
        self.assertIn("الشبكات", pages[0].text)

    def test_scanned_pdf_reports_ocr_limit_honestly(self) -> None:
        with patch.object(ingestion, "_extract_pdf", return_value=[]):
            with self.assertRaises(ingestion.UnsupportedFormat) as raised:
                ingestion.extract_pages(Path("scan.pdf"), "scan.pdf")
        self.assertIn("OCR is not configured", str(raised.exception))

    def test_line_structure_is_preserved_when_splitting(self) -> None:
        block = "\n".join([f"line {i} of code" for i in range(80)])
        pieces = ingestion._split_long_block(block, max_chars=200)
        self.assertTrue(all(len(piece) <= 200 for piece in pieces))
        self.assertTrue(any("\n" in piece for piece in pieces))


class _FakeHttpResponse:
    def __init__(self, content: str) -> None:
        self._body = json.dumps({"choices": [{"message": {"content": content}}]}).encode()

    def read(self) -> bytes:
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class LlmTests(unittest.TestCase):
    def test_json_repair_retry_once(self) -> None:
        replies = iter(["not json at all", '{"questions": []}'])
        payloads = []

        def fake_urlopen(request, timeout=None):
            payloads.append(json.loads(request.data.decode()))
            return _FakeHttpResponse(next(replies))

        with patch.dict(os.environ, {"APINEX_API_KEY": "test-key"}), patch(
            "backend.study_agent.llm.urllib.request.urlopen", side_effect=fake_urlopen
        ):
            text = llm.invoke_text(
                llm._HttpQwenChat(), "System", "Return ONE JSON object and nothing else."
            )
        self.assertEqual(text, '{"questions": []}')
        self.assertEqual(len(payloads), 2)
        self.assertEqual(payloads[0]["temperature"], 0.1)
        self.assertEqual(payloads[0]["max_tokens"], 6000)
        self.assertEqual(payloads[1]["temperature"], 0.0)

    def test_free_text_is_not_repaired(self) -> None:
        calls = {"count": 0}

        def fake_urlopen(request, timeout=None):
            calls["count"] += 1
            return _FakeHttpResponse("A plain explanation.")

        with patch.dict(os.environ, {"APINEX_API_KEY": "test-key"}), patch(
            "backend.study_agent.llm.urllib.request.urlopen", side_effect=fake_urlopen
        ):
            text = llm.invoke_text(llm._HttpQwenChat(), "System", "Explain gradients.")
        self.assertEqual(text, "A plain explanation.")
        self.assertEqual(calls["count"], 1)

    def test_429_retries_with_retry_after(self) -> None:
        attempts = {"count": 0}
        sleeps: list[float] = []

        def fake_urlopen(request, timeout=None):
            attempts["count"] += 1
            if attempts["count"] == 1:
                raise urllib.error.HTTPError(
                    request.full_url, 429, "rate limited",
                    {"Retry-After": "3"}, io.BytesIO(b"slow down"),
                )
            return _FakeHttpResponse("OK")

        with patch.dict(os.environ, {"APINEX_API_KEY": "test-key"}), patch(
            "backend.study_agent.llm.urllib.request.urlopen", side_effect=fake_urlopen
        ), patch.object(llm.time, "sleep", side_effect=sleeps.append):
            text = llm.invoke_text(llm._HttpQwenChat(), "System", "Say OK")
        self.assertEqual(text, "OK")
        self.assertEqual(attempts["count"], 2)
        self.assertTrue(sleeps and sleeps[0] >= 3)


class TutorSummarizerTests(unittest.TestCase):
    def test_tutor_step_body_preserves_code_lines(self) -> None:
        raw = json.dumps(
            {
                "content": "Loops repeat work.",
                "steps": [{"title": "Code", "body": "for i in range(3):\n    print(i)\n\nDone."}],
            }
        )
        structured = structure_tutor_output(raw)
        assert structured is not None
        self.assertIn("for i in range(3):\n    print(i)", structured["steps"][0]["body"])

    def test_summarizer_truncation_is_surfaced(self) -> None:
        ctx = AgentContext(
            owner_id="owner", message="Summarize", history=[], file_ids=[], files=[], llm=object()
        )
        notes = ["detail " * 400, "more " * 400]
        stats: dict = {}
        with patch.object(summarizer, "call_model", return_value="Short summary"), patch.object(
            summarizer, "MAX_REDUCE_LEVELS", 0
        ), patch.object(summarizer, "FINAL_REDUCE_CHARS", 1000):
            summary, _calls = summarizer._reduce_notes(
                ctx, "notes.pdf", "(outline)", notes, history_text="(none)", stats=stats
            )
        self.assertTrue(stats.get("truncated"))
        self.assertIn("could not be included", summary)


if __name__ == "__main__":
    unittest.main()
