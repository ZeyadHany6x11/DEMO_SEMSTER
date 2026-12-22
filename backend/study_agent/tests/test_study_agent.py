"""Unit tests for Study Agent routing, chunking, prompts and persistence."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.study_agent import ingestion, prompts, store
from backend.study_agent.agents import routing
from backend.study_agent.agents.base import parse_json_object
from backend.study_agent.agents.quiz import _normalize_question
from backend.study_agent.agents.tutor import structure_tutor_output
from backend.study_agent.orchestrator import resolve_intent


class RoutingTests(unittest.TestCase):
    def test_routes_study_requests_to_separate_agents(self) -> None:
        self.assertEqual(resolve_intent("Explain backpropagation to me", has_files=True), "tutor")
        self.assertEqual(resolve_intent("Summarize chapters 2 and 3 for revision", has_files=True), "summarizer")
        self.assertEqual(resolve_intent("Quiz me on this topic, one question at a time", has_files=True), "quiz")
        self.assertEqual(resolve_intent("Create a difficult exam from these two lectures", has_files=True), "exam")
        self.assertEqual(resolve_intent("Find a course that explains this topic more deeply", has_files=True), "course_search")
        self.assertEqual(resolve_intent("Turn this lecture into a 7-minute video", has_files=True), "video")

    def test_arabic_requests(self) -> None:
        self.assertEqual(resolve_intent("لخص هذا الملف", has_files=True), "summarizer")
        self.assertEqual(resolve_intent("اختبرني على هذا الموضوع", has_files=True), "quiz")
        self.assertEqual(resolve_intent("اصنع فيديو شرح", has_files=True), "video")

    def test_explicit_agent_hint_wins(self) -> None:
        self.assertEqual(resolve_intent("hello", has_files=True, agent_hint="quiz"), "quiz")
        self.assertEqual(resolve_intent("hello", has_files=True, agent_hint="unknown"), "tutor")

    def test_duration_and_count_parsing(self) -> None:
        self.assertEqual(routing.parse_duration_minutes("Make a 12-minute video lesson"), 12)
        self.assertEqual(routing.parse_duration_minutes("Make a video lesson"), 7)
        self.assertEqual(routing.parse_count("Give me 6 questions"), 6)
        self.assertEqual(routing.parse_count("Quiz me"), 4)


class ChunkingTests(unittest.TestCase):
    def test_chunks_preserve_page_and_slide_provenance(self) -> None:
        pages = [
            ingestion.ExtractedPage(text="# Forward Pass\nInputs flow through the network.\n\n## Loss\nMeasure the error.", page_number=4),
            ingestion.ExtractedPage(text="Backpropagation applies the chain rule.", slide_number=9),
        ]
        chunks = ingestion.chunk_pages(pages, max_chars=200)
        self.assertTrue(chunks)
        self.assertEqual(chunks[0].page_number, 4)
        self.assertEqual(chunks[-1].slide_number, 9)
        self.assertTrue(any((chunk.metadata or {}).get("section") == "Forward Pass" for chunk in chunks))

    def test_long_block_splits_with_overlap(self) -> None:
        sentence = "Backpropagation computes gradients for each weight in the network. "
        page = ingestion.ExtractedPage(text=sentence * 20, page_number=1)
        chunks = ingestion.chunk_pages([page], max_chars=300, overlap=60)
        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(len(chunk.content) <= 360 for chunk in chunks))

    def test_empty_pages_produce_no_chunks(self) -> None:
        self.assertEqual(ingestion.chunk_pages([]), [])


class JsonParsingTests(unittest.TestCase):
    def test_parses_fenced_json_with_braces_in_strings(self) -> None:
        value = parse_json_object('```json\n{"title": "Quiz {1}", "questions": [{"prompt": "x"}]}\n```')
        self.assertEqual(value, {"title": "Quiz {1}", "questions": [{"prompt": "x"}]})
        self.assertIsNone(parse_json_object("not json"))

    def test_quiz_question_normalization_rejects_invalid_answers(self) -> None:
        valid = _normalize_question(
            {"prompt": "What is 2+2?", "options": ["3", "4", "5"], "answer_index": 1, "type": "multiple_choice"},
            1,
        )
        self.assertIsNotNone(valid)
        assert valid is not None
        self.assertEqual(valid["answer_index"], 1)
        self.assertIsNone(_normalize_question({"prompt": "Bad", "options": ["a", "b"], "answer_index": 9}, 2))


class TutorStructureTests(unittest.TestCase):
    def test_structured_tutor_json_is_normalized(self) -> None:
        raw = (
            "```json\n"
            '{"content": "Backpropagation trains networks.", '
            '"steps": [{"title": "Forward Pass", "body": "Inputs produce a prediction."}, {"title": "", "body": "skip"}, '
            '{"title": "Backward Pass", "body": "Chain rule computes gradients."}], '
            '"equation": {"latex": "w = w − η · ∂L/∂w", "numerator": "∂L", "denominator": "∂w", "caption": "update rule"}, '
            '"takeaway": "Gradients tell each weight how to change."}\n```'
        )
        structured = structure_tutor_output(raw)
        self.assertIsNotNone(structured)
        assert structured is not None
        self.assertEqual(structured["content"], "Backpropagation trains networks.")
        self.assertEqual([step["index"] for step in structured["steps"]], [1, 2])
        self.assertEqual(structured["steps"][1]["title"], "Backward Pass")
        self.assertEqual(structured["equation"]["numerator"], "∂L")
        self.assertEqual(structured["equation"]["denominator"], "∂w")
        self.assertEqual(structured["takeaway"], "Gradients tell each weight how to change.")

    def test_equation_fraction_is_dropped_when_marker_is_missing(self) -> None:
        raw = '{"content": "Answer", "equation": {"latex": "E = mc²", "numerator": "a", "denominator": "b"}}'
        structured = structure_tutor_output(raw)
        assert structured is not None
        self.assertIsNone(structured["equation"]["numerator"])
        self.assertIsNone(structured["equation"]["denominator"])
        self.assertEqual(structured["steps"], [])
        self.assertIsNone(structured["takeaway"])

    def test_plain_markdown_answer_falls_back(self) -> None:
        self.assertIsNone(structure_tutor_output("## What it is\nBackpropagation is..."))
        self.assertIsNone(structure_tutor_output('{"steps": []}'))


class EmbeddingSharingTests(unittest.TestCase):
    def test_shared_model_must_expose_encode(self) -> None:
        from backend.study_agent import embeddings

        original_model, original_attempted = embeddings._MODEL, embeddings._MODEL_ATTEMPTED
        try:
            embeddings._MODEL = None
            embeddings._MODEL_ATTEMPTED = False
            # A chat model (for example one with .invoke) is not an embedding model.
            embeddings.use_shared_model(object())
            self.assertIsNone(embeddings._MODEL)
            self.assertFalse(embeddings._MODEL_ATTEMPTED)

            class FakeEmbeddings:
                def encode(self, texts, normalize_embeddings=True, show_progress_bar=False):
                    return [[1.0, 0.0] for _ in texts]

            embeddings.use_shared_model(FakeEmbeddings())
            self.assertTrue(embeddings.embeddings_available())
            self.assertEqual(embeddings.embed_texts(["a", "b"]), [[1.0, 0.0], [1.0, 0.0]])
        finally:
            embeddings._MODEL, embeddings._MODEL_ATTEMPTED = original_model, original_attempted


class PromptFilesTests(unittest.TestCase):
    def test_every_agent_has_an_instruction_file(self) -> None:
        names = set(prompts.prompt_names())
        for required in ("system", "tutor", "summarizer", "quiz", "exam", "course_search", "video"):
            self.assertIn(required, names)
        text = prompts.render_prompt("tutor", message="Explain X", context="ctx", files="-", history="-")
        self.assertIn("Explain X", text)
        self.assertIn("ctx", text)


class StoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp.name) / "study.sqlite3"
        self.patch = patch.object(store, "STUDY_DB_PATH", self.db_path)
        self.patch.start()
        store.initialize()

    def tearDown(self) -> None:
        self.patch.stop()
        self.temp.cleanup()

    def test_owner_scoped_files_chunks_messages_and_artifacts(self) -> None:
        owner = "student:SYN-DS-004"
        other = "student:SYN-DS-005"
        file = store.create_file(
            owner_id=owner,
            filename="Neural Networks.pdf",
            storage_key="x/abc.pdf",
            mime_type="application/pdf",
            size_bytes=1200,
            status="READY",
        )
        store.update_file_status(owner, file["id"], "READY", page_count=42)
        self.assertEqual(len(store.list_files(owner)), 1)
        self.assertEqual(store.list_files(other), [])
        self.assertIsNone(store.get_file(other, file["id"]))
        self.assertIsNone(store.delete_file(other, file["id"]))

        chunks = [ingestion.Chunk(content="Backpropagation uses the chain rule.", page_number=18, metadata={"section": "Backpropagation"})]
        store.replace_chunks(owner, file["id"], chunks, None)
        owner_chunks = store.list_chunks(owner, [file["id"]])
        other_chunks = store.list_chunks(other, [file["id"]])
        self.assertEqual(len(owner_chunks), 1)
        self.assertEqual(other_chunks, [])
        self.assertEqual(owner_chunks[0]["page_number"], 18)

        store.seed_progress(owner, file["id"], ["Introduction", "Forward Propagation", "Backpropagation"])
        progress = store.get_progress(owner, file["id"])
        self.assertEqual(progress["total"], 3)
        self.assertEqual(progress["topics"][0]["status"], "current")
        store.mark_topic_completed(owner, file["id"])
        self.assertEqual(store.get_progress(owner, file["id"])["completed"], 1)

        conversation = store.create_conversation(owner, "Backprop help", [file["id"]])
        store.append_message(owner, conversation["id"], "user", "Explain backpropagation")
        artifact = store.create_artifact(
            owner, conversation["id"], "quiz", "Backpropagation quiz", "READY", {"questions": [{"prompt": "Q"}]}
        )
        assistant = store.append_message(
            owner, conversation["id"], "assistant", "Here is a quiz", {"tool": {"id": "quiz", "label": "Prepared a quiz", "status": "done"}}, artifact["id"]
        )
        self.assertEqual(assistant["artifact"]["type"], "quiz")
        loaded = store.get_conversation(owner, conversation["id"])
        assert loaded is not None
        self.assertEqual(len(loaded["messages"]), 2)
        self.assertIsNone(store.get_conversation(other, conversation["id"]))
        self.assertFalse(store.delete_conversation(other, conversation["id"]))

        self.assertIsNotNone(store.delete_file(owner, file["id"]))
        self.assertEqual(store.list_chunks(owner), [])
        self.assertEqual(store.list_files(owner), [])

    def test_conversation_scope_rejects_other_owner_message(self) -> None:
        conversation = store.create_conversation("student:A", "Mine", [])
        with self.assertRaises(PermissionError):
            store.append_message("student:B", conversation["id"], "user", "hello")


if __name__ == "__main__":
    unittest.main()
