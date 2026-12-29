"""Unit tests for Study Agent routing, chunking, prompts and persistence."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from backend.study_agent import grading, ingestion, llm, prompts, store, video_render, worker
from backend.study_agent.agents import routing, summarizer, web_search
from backend.study_agent.agents.base import AgentContext, parse_json_object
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


class _FakeResponse:
    def __init__(self, body: dict) -> None:
        self._body = json.dumps(body).encode("utf-8")

    def read(self) -> bytes:
        return self._body

    def __enter__(self) -> "_FakeResponse":
        return self

    def __exit__(self, *exc: object) -> bool:
        return False


class HttpTransportTests(unittest.TestCase):
    def test_http_transport_uses_only_configured_qwen_endpoint_and_model(self) -> None:
        captured: dict[str, object] = {}

        def fake_urlopen(request, timeout=None):
            captured["url"] = request.full_url
            captured["headers"] = dict(request.headers)
            captured["payload"] = json.loads(request.data.decode("utf-8"))
            return _FakeResponse({"choices": [{"message": {"content": "OK"}}]})

        with patch.dict(os.environ, {"APINEX_API_KEY": "test-key-value"}, clear=False), patch(
            "backend.study_agent.llm.urllib.request.urlopen", side_effect=fake_urlopen
        ):
            client = llm._HttpQwenChat()
            answer = llm.invoke_text(client, "System rules", "Say OK")

        self.assertEqual(answer, "OK")
        self.assertEqual(captured["url"], "https://api.apinex.bond/v1/chat/completions")
        headers = captured["headers"]
        assert isinstance(headers, dict)
        self.assertEqual(headers.get("Authorization"), "Bearer test-key-value")
        payload = captured["payload"]
        assert isinstance(payload, dict)
        self.assertEqual(payload["model"], "free/qwen4-35B-A3B")
        self.assertEqual(
            payload["messages"],
            [{"role": "system", "content": "System rules"}, {"role": "user", "content": "Say OK"}],
        )

    def test_http_transport_never_falls_back_to_another_model(self) -> None:
        client = llm._HttpQwenChat(max_retries=0)
        with patch.dict(os.environ, {"APINEX_API_KEY": ""}, clear=False), patch.dict(
            os.environ, {"OPENAI_API_KEY": ""}, clear=False
        ):
            with self.assertRaises(llm.StudyModelUnavailable):
                client.invoke([{"role": "user", "content": "hi"}])


class WorkerRecoveryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.db_patch = patch.object(store, "STUDY_DB_PATH", self.root / "study.sqlite3")
        self.db_patch.start()
        self.files_patch = patch.object(worker, "STUDY_FILES_DIR", self.root / "files")
        self.files_patch.start()
        (self.root / "files").mkdir(parents=True, exist_ok=True)
        store.initialize()

    def tearDown(self) -> None:
        self.db_patch.stop()
        self.files_patch.stop()
        self.temp.cleanup()

    def test_recovers_unfinished_files_and_video_jobs(self) -> None:
        owner = "student:RECOVER-1"
        existing = self.root / "files" / "existing.txt"
        existing.write_text("hello", encoding="utf-8")
        queued = store.create_file(
            owner_id=owner,
            filename="notes.txt",
            storage_key="existing.txt",
            mime_type="text/plain",
            size_bytes=5,
            status="QUEUED",
        )
        missing = store.create_file(
            owner_id=owner,
            filename="gone.pdf",
            storage_key="gone.pdf",
            mime_type="application/pdf",
            size_bytes=10,
            status="PROCESSING",
        )
        conversation = store.create_conversation(owner, "Video", [])
        artifact = store.create_artifact(owner, conversation["id"], "video_plan", "Lesson", "SCRIPTED", {})
        scripted = store.create_job(owner, "video_render", artifact["id"], "SCRIPTED", 25)
        running = store.create_job(owner, "video_render", artifact["id"], "RUNNING", 80)
        done = store.create_job(owner, "video_render", artifact["id"], "COMPLETED", 100)
        other = store.create_job(owner, "other_job", None, "QUEUED", 0)

        pending = worker.StudyWorker()
        pending.submit_ingestion = MagicMock()
        pending.submit_video_job = MagicMock()
        pending._recover_pending()

        submitted_files = [call.args[:2] for call in pending.submit_ingestion.call_args_list]
        self.assertEqual(submitted_files, [(owner, queued["id"])])
        failed = store.get_file(owner, missing["id"])
        assert failed is not None
        self.assertEqual(failed["status"], "FAILED")
        self.assertIn("no longer available", failed["error"] or "")

        submitted_jobs = {call.args[1] for call in pending.submit_video_job.call_args_list}
        self.assertEqual(submitted_jobs, {scripted["id"], running["id"]})
        self.assertNotIn(done["id"], submitted_jobs)
        self.assertNotIn(other["id"], submitted_jobs)
        reset = store.get_job(owner, running["id"])
        assert reset is not None
        self.assertEqual(reset["status"], "QUEUED")
        self.assertEqual(reset["progress"], 25)

    def test_update_artifact_and_storage_key_are_owner_scoped(self) -> None:
        owner = "student:ART-1"
        other = "student:ART-2"
        artifact = store.create_artifact(owner, None, "summary", "Summary", "READY", {"steps": 1})
        updated = store.update_artifact(
            owner,
            artifact["id"],
            status="COMPLETED",
            metadata={"steps": 2},
            storage_key="video/lesson.mp4",
        )
        assert updated is not None
        self.assertEqual(updated["status"], "COMPLETED")
        self.assertEqual(updated["metadata"], {"steps": 2})
        self.assertEqual(store.get_artifact_storage_key(owner, artifact["id"]), "video/lesson.mp4")
        self.assertIsNone(store.update_artifact(other, artifact["id"], status="FAILED"))
        self.assertIsNone(store.get_artifact_storage_key(other, artifact["id"]))


class _TempStoreCase(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.db_patch = patch.object(store, "STUDY_DB_PATH", self.root / "study.sqlite3")
        self.db_patch.start()
        self.artifacts_patch = patch.object(video_render, "STUDY_ARTIFACTS_DIR", self.root / "artifacts")
        self.artifacts_patch.start()
        store.initialize()

    def tearDown(self) -> None:
        self.db_patch.stop()
        self.artifacts_patch.stop()
        self.temp.cleanup()


class SummarizerTests(_TempStoreCase):
    def test_long_document_uses_map_reduce_and_covers_every_chunk(self) -> None:
        owner = "student:SUM-1"
        file = store.create_file(
            owner_id=owner,
            filename="long-notes.pdf",
            storage_key="x/long.pdf",
            mime_type="application/pdf",
            size_bytes=100,
            status="READY",
        )
        chunks = [
            ingestion.Chunk(content=f"MARKER-{label} " + ("content " * 1200), page_number=index, metadata={"section": f"Section {label}"})
            for index, label in enumerate(("A", "B", "C"), start=1)
        ]
        self.assertEqual(store.replace_chunks(owner, file["id"], chunks, None), 3)
        self.assertGreater(sum(len(chunk.content) for chunk in chunks), summarizer.MAP_BATCH_CHARS)

        prompts: list[str] = []

        def fake_invoke(_llm, _system, user_prompt):
            prompts.append(user_prompt)
            if "Batch" in user_prompt and "extracting faithful study notes" in user_prompt:
                return f"Batch notes {len(prompts)}"
            return "Merged revision summary"

        ctx = AgentContext(
            owner_id=owner,
            message="Summarize the whole document",
            history=[{"role": "user", "content": "Focus on definitions"}],
            file_ids=[file["id"]],
            files=[store.get_file(owner, file["id"])],
            llm=object(),
        )
        with patch("backend.study_agent.agents.base.invoke_text", side_effect=fake_invoke):
            output = summarizer.run(ctx)

        self.assertEqual(output.artifact_type, "summary")
        self.assertEqual(output.artifact_metadata["summary_mode"], "map-reduce")
        stats = output.artifact_metadata["summary_stats"][0]
        self.assertEqual(stats["chunks"], 3)
        self.assertEqual(stats["mode"], "map-reduce")
        self.assertGreaterEqual(stats["batches"], 2)
        self.assertGreaterEqual(len(prompts), stats["batches"] + 1)
        map_prompts = [item for item in prompts if "extracting faithful study notes" in item]
        for label in ("A", "B", "C"):
            self.assertTrue(any(f"MARKER-{label}" in item for item in map_prompts), label)
        self.assertIn("Merged revision summary", output.content)
        self.assertEqual(len(output.citations), 3)

    def test_reduce_recurses_when_notes_exceed_final_budget(self) -> None:
        calls = 0

        def fake_invoke(_llm, _system, user_prompt):
            nonlocal calls
            calls += 1
            return f"condensed-{calls}"

        ctx = AgentContext(
            owner_id="student:SUM-2",
            message="Summarize",
            history=[],
            file_ids=[],
            files=[],
            llm=object(),
        )
        notes = [f"Note {index} " + ("detail " * 18) for index in range(4)]
        with patch("backend.study_agent.agents.base.invoke_text", side_effect=fake_invoke), patch.object(
            summarizer, "FINAL_REDUCE_CHARS", 260
        ), patch.object(summarizer, "REDUCE_BATCH_CHARS", 460):
            final, call_count = summarizer._reduce_notes(
                ctx, "notes.pdf", "(outline)", notes, history_text="(none)"
            )
        self.assertGreaterEqual(call_count, 2)
        self.assertEqual(call_count, calls)
        self.assertTrue(final)


class GradingTests(_TempStoreCase):
    def _quiz_artifact(self, owner: str) -> dict:
        conversation = store.create_conversation(owner, "Quiz", [])
        return store.create_artifact(
            owner,
            conversation["id"],
            "quiz",
            "Quiz",
            "READY",
            {
                "questions": [
                    {
                        "id": "q1",
                        "type": "multiple_choice",
                        "prompt": "Pick B",
                        "options": ["A", "B"],
                        "answer_index": 1,
                        "explanation": "B is correct.",
                        "topic": "T1",
                    },
                    {
                        "id": "q2",
                        "type": "true_false",
                        "prompt": "True?",
                        "options": ["True", "False"],
                        "answer_index": 0,
                        "explanation": "True.",
                        "topic": "T2",
                    },
                    {
                        "id": "q3",
                        "type": "fill_blank",
                        "prompt": "Name the optimizer",
                        "options": [],
                        "answer_index": "gradient descent",
                        "explanation": "Gradient descent.",
                        "topic": "T1",
                    },
                ]
            },
        )

    def test_quiz_grades_deterministically_and_reports_details(self) -> None:
        owner = "student:GRADE-1"
        artifact = self._quiz_artifact(owner)
        result = grading.grade_quiz(artifact, {"q1": 1, "q2": 1, "q3": "Gradient descent."})
        self.assertEqual(result["kind"], "quiz")
        self.assertEqual(result["correct"], 2)
        self.assertEqual(result["total"], 3)
        self.assertEqual(result["percent"], 67)
        by_id = {item["id"]: item for item in result["results"]}
        self.assertTrue(by_id["q1"]["correct"])
        self.assertFalse(by_id["q2"]["correct"])
        self.assertTrue(by_id["q3"]["correct"])
        self.assertEqual(by_id["q2"]["expected_answer"], "True")

    def test_attempts_are_owner_scoped_and_latest_is_returned(self) -> None:
        owner = "student:GRADE-2"
        other = "student:GRADE-3"
        artifact = self._quiz_artifact(owner)
        result = grading.grade_quiz(artifact, {"q1": 1})
        attempt = store.create_attempt(owner, artifact["id"], "quiz", {"q1": 1}, result, score_percent=result["percent"])
        latest = store.get_latest_attempt(owner, artifact["id"], "quiz")
        assert latest is not None
        self.assertEqual(latest["id"], attempt["id"])
        self.assertEqual(latest["score_percent"], 33)
        self.assertIsNone(store.get_latest_attempt(other, artifact["id"], "quiz"))
        with self.assertRaises(PermissionError):
            store.create_attempt(other, artifact["id"], "quiz", {}, result)
        store.delete_artifact(owner, artifact["id"])
        self.assertIsNone(store.get_latest_attempt(owner, artifact["id"], "quiz"))

    def _exam_artifact(self, owner: str) -> dict:
        conversation = store.create_conversation(owner, "Exam", [])
        return store.create_artifact(
            owner,
            conversation["id"],
            "exam",
            "Exam",
            "READY",
            {
                "sections": [
                    {
                        "title": "Section A",
                        "marks": 10,
                        "questions": [
                            {
                                "id": "e1",
                                "type": "multiple_choice",
                                "prompt": "Pick B",
                                "options": ["A", "B"],
                                "answer_index": 1,
                                "answer": "B",
                                "marks": 2,
                                "rubric": "1 mark for B",
                            },
                            {
                                "id": "e2",
                                "type": "short_answer",
                                "prompt": "Explain backpropagation",
                                "options": [],
                                "answer_index": None,
                                "answer": "Backpropagation applies the chain rule to compute gradients.",
                                "marks": 8,
                                "rubric": "2 chain rule, 3 gradient computation, 3 clarity",
                            },
                        ],
                    }
                ]
            },
        )

    def test_exam_grades_objective_and_evaluates_open_answer(self) -> None:
        owner = "student:GRADE-4"
        artifact = self._exam_artifact(owner)
        model_reply = json.dumps(
            {"results": [{"id": "e2", "awarded": 6, "feedback": "Clear, missing a worked example."}]}
        )
        with patch.object(grading, "_call_grading_model", return_value=model_reply) as mocked:
            result = grading.evaluate_exam(artifact, {"e1": 1, "e2": "The chain rule computes gradients."})
        mocked.assert_called_once()
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["awarded_marks"], 8)
        self.assertEqual(result["total_marks"], 10)
        self.assertEqual(result["percent"], 80)
        by_id = {item["id"]: item for item in result["results"]}
        self.assertEqual(by_id["e1"]["awarded"], 2)
        self.assertEqual(by_id["e2"]["awarded"], 6)
        self.assertIn("missing a worked example", by_id["e2"]["feedback"])

    def test_exam_marks_partial_when_model_cannot_evaluate_open_answers(self) -> None:
        owner = "student:GRADE-5"
        artifact = self._exam_artifact(owner)
        with patch.object(
            grading, "_call_grading_model", side_effect=llm.StudyModelUnavailable("Provider rate limit reached.")
        ):
            result = grading.evaluate_exam(artifact, {"e1": 1, "e2": "Some answer"})
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["awarded_marks"], 2)
        self.assertEqual(result["total_marks"], 10)
        self.assertEqual(result["pending_ids"], ["e2"])
        self.assertIn("rate limit", result["error"] or "")
        by_id = {item["id"]: item for item in result["results"]}
        self.assertFalse(by_id["e2"]["evaluated"])
        self.assertIsNone(by_id["e2"]["awarded"])


class WebSearchTests(unittest.TestCase):
    HTML = """
    <table>
    <tr><td>1.</td><td><a rel="nofollow" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.edu%2Fcourse%3Fa%3D1&amp;rut=abc" class='result-link'>Intro to <b>ML</b></a></td></tr>
    <tr><td></td><td class='result-snippet'>Learn <b>ML</b> basics &amp; more.</td></tr>
    <tr><td>2.</td><td><a class="result-link" href="https://direct.example/course">Direct <i>Course</i></a></td></tr>
    <tr><td></td><td class="result-snippet">Second snippet.</td></tr>
    </table>
    """

    def test_parses_duckduckgo_lite_links_and_redirects(self) -> None:
        results = web_search.parse_ddg_lite(self.HTML)
        self.assertEqual(len(results), 2)
        self.assertEqual(results[0]["title"], "Intro to ML")
        self.assertEqual(results[0]["url"], "https://example.edu/course?a=1")
        self.assertEqual(results[0]["snippet"], "Learn ML basics & more.")
        self.assertEqual(results[0]["provider"], "duckduckgo")
        self.assertEqual(results[1]["url"], "https://direct.example/course")
        self.assertEqual(results[1]["title"], "Direct Course")

    def test_parses_wikipedia_and_openalex_payloads(self) -> None:
        wiki = web_search.parse_wikipedia(
            {"query": {"search": [{"title": "Backpropagation", "snippet": "A <span class=\"searchmatch\">method</span>"}]}}
        )
        self.assertEqual(wiki[0]["url"], "https://en.wikipedia.org/wiki/Backpropagation")
        self.assertEqual(wiki[0]["snippet"], "A method")
        openalex = web_search.parse_openalex(
            {
                "results": [
                    {
                        "display_name": "Deep Learning",
                        "doi": "https://doi.org/10.1/abc",
                        "publication_year": 2024,
                        "primary_location": {
                            "landing_page_url": "https://publisher.example/deep-learning",
                            "source": {"display_name": "Journal of ML"},
                        },
                    },
                    {"display_name": "No URL work", "primary_location": None},
                ]
            }
        )
        self.assertEqual(len(openalex), 1)
        self.assertEqual(openalex[0]["url"], "https://publisher.example/deep-learning")
        self.assertIn("2024", openalex[0]["snippet"])
        self.assertIn("Journal of ML", openalex[0]["snippet"])
        self.assertEqual(openalex[0]["provider"], "openalex")

    def test_keyless_search_falls_back_to_wikipedia_and_openalex(self) -> None:
        with patch.object(web_search, "configured_provider", return_value="keyless"), patch.object(
            web_search, "search_ddg_lite", side_effect=web_search.WebSearchError("blocked")
        ), patch.object(
            web_search,
            "search_wikipedia",
            return_value=[{"title": "Backpropagation", "url": "https://en.wikipedia.org/wiki/Backpropagation", "snippet": "", "provider": "wikipedia"}],
        ), patch.object(
            web_search,
            "search_openalex",
            return_value=[{"title": "Paper", "url": "https://doi.org/10.1/x", "snippet": "2023", "provider": "openalex"}],
        ):
            results = web_search.search_web("backpropagation", limit=3)
        self.assertEqual([item["provider"] for item in results], ["wikipedia", "openalex"])

    def test_keyless_search_reports_real_failure_when_all_providers_fail(self) -> None:
        with patch.object(web_search, "configured_provider", return_value="keyless"), patch.object(
            web_search, "search_ddg_lite", side_effect=web_search.WebSearchError("ddg down")
        ), patch.object(
            web_search, "search_wikipedia", side_effect=web_search.WebSearchError("wiki down")
        ), patch.object(
            web_search, "search_openalex", side_effect=web_search.WebSearchError("openalex down")
        ):
            with self.assertRaises(web_search.WebSearchError) as context:
                web_search.search_web("backpropagation")
        self.assertIn("ddg down", str(context.exception))


class VideoRenderTests(_TempStoreCase):
    def _artifact(self, owner: str, metadata: dict) -> dict:
        conversation = store.create_conversation(owner, "Video", [])
        return store.create_artifact(owner, conversation["id"], "video_plan", "Lesson", "SCRIPTED", metadata)

    def test_renders_a_real_playable_mp4_and_marks_job_completed(self) -> None:
        owner = "student:VID-1"
        artifact = self._artifact(
            owner,
            {
                "title": "Backpropagation Basics",
                "duration_minutes": 1,
                "scenes": [
                    {
                        "index": 1,
                        "title": "Chain rule",
                        "start_seconds": 0,
                        "end_seconds": 2,
                        "narration": "",
                        "on_screen_text": ["Gradients flow backwards", "Weights are updated"],
                        "visual": "Diagram",
                    }
                ],
                "status": "SCRIPTED",
                "render_state": "queued",
            },
        )
        job = store.create_job(owner, "video_render", artifact["id"], "SCRIPTED", 25)
        available, error = video_render.render_available()
        self.assertTrue(available, error)
        video_render.process_job(owner, job["id"], artifact["id"])

        done_job = store.get_job(owner, job["id"])
        assert done_job is not None
        self.assertEqual(done_job["status"], "COMPLETED")
        self.assertEqual(done_job["progress"], 100)
        done = store.get_artifact(owner, artifact["id"])
        assert done is not None
        self.assertEqual(done["status"], "COMPLETED")
        self.assertEqual(done["metadata"]["render_state"], "completed")
        # Audio-first timeline: empty narration falls back to speaking the
        # title/bullets, and the rendered length follows the actual audio
        # (or its timed-silence estimate offline) instead of being padded
        # or trimmed to the planned 60 seconds.
        self.assertIn(done["metadata"]["audio_mode"], {"silent", "narrated"})
        self.assertGreater(done["metadata"]["video"]["duration_seconds"], 0)
        self.assertLess(done["metadata"]["video"]["duration_seconds"], 60.0)
        self.assertEqual(done["metadata"]["planned_duration_seconds"], 60.0)
        key = store.get_artifact_storage_key(owner, artifact["id"])
        assert key is not None
        self.assertIsNone(store.get_artifact_storage_key("student:OTHER", artifact["id"]))
        path = self.root / "artifacts" / key
        self.assertTrue(path.is_file())
        data = path.read_bytes()
        self.assertGreater(len(data), 2048)
        self.assertEqual(data[4:8], b"ftyp")

    def test_missing_scenes_fail_and_failure_is_persisted(self) -> None:
        owner = "student:VID-2"
        artifact = self._artifact(owner, {"title": "Empty", "scenes": []})
        job = store.create_job(owner, "video_render", artifact["id"], "SCRIPTED", 25)
        local_worker = worker.StudyWorker()
        local_worker._process_video(owner, job["id"], artifact["id"])
        failed_job = store.get_job(owner, job["id"])
        failed_artifact = store.get_artifact(owner, artifact["id"])
        assert failed_job is not None and failed_artifact is not None
        self.assertEqual(failed_job["status"], "FAILED")
        self.assertIn("no scenes", (failed_job["error"] or "").lower())
        self.assertEqual(failed_artifact["status"], "FAILED")
        self.assertEqual(failed_artifact["metadata"]["render_state"], "failed")

    def test_failure_marks_job_and_artifact_failed(self) -> None:
        owner = "student:VID-3"
        artifact = self._artifact(owner, {"title": "Will fail", "scenes": [{"title": "One"}]})
        job = store.create_job(owner, "video_render", artifact["id"], "SCRIPTED", 25)
        local_worker = worker.StudyWorker()
        with patch.object(video_render, "process_job", side_effect=video_render.VideoRenderError("encoder exploded")):
            local_worker._process_video(owner, job["id"], artifact["id"])
        failed_job = store.get_job(owner, job["id"])
        failed_artifact = store.get_artifact(owner, artifact["id"])
        assert failed_job is not None and failed_artifact is not None
        self.assertEqual(failed_job["status"], "FAILED")
        self.assertIn("encoder exploded", failed_job["error"] or "")
        self.assertEqual(failed_artifact["metadata"]["render_state"], "failed")
        self.assertIn("encoder exploded", failed_artifact["metadata"]["render_error"] or "")


if __name__ == "__main__":
    unittest.main()

