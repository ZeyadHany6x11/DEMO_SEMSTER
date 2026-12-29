"""Quiz/exam strength: choice prompts, full counts, exact marks caps."""

from __future__ import annotations

import json
import re
import unittest
from unittest.mock import patch

from backend.study_agent import grading, orchestrator, retrieval
from backend.study_agent.agents import exam, quiz, routing
from backend.study_agent.agents.base import AgentContext


def _ctx(message: str, history=None) -> AgentContext:
    chunks = [
        retrieval.RetrievedChunk(
            chunk_id=f"c{i}", file_id="f1", file_name="lectures.pdf",
            content=f"Topic {i}: concept {i} explained with examples.",
            page=i + 1, slide=None, sheet_name=None, section=f"S{i}", score=1.0,
        )
        for i in range(24)
    ]
    return AgentContext(
        owner_id="owner", message=message, history=history or [],
        file_ids=["f1"], files=[{"id": "f1", "name": "lectures.pdf", "status": "READY"}],
        retrieved=chunks, llm=object(),
    )


class FakeModel:
    """Returns exactly the batch spec, unique questions, optionally short."""

    def __init__(self, short_first: int = 0, duplicate: bool = False):
        self.calls = 0
        self.counter = 0
        self.short_first = short_first
        self.duplicate = duplicate
        self.prompts: list[str] = []

    def __call__(self, ctx, prompt: str) -> str:
        self.calls += 1
        self.prompts.append(prompt)
        questions = []
        for count, kind in re.findall(
            r"- (\d+) x (multiple_choice|true_false|short_answer|article)", prompt
        ):
            for _ in range(int(count)):
                self.counter += 1
                n = self.counter
                if kind == "multiple_choice":
                    questions.append({
                        "type": kind, "prompt": f"MCQ question {n}?",
                        "options": [f"right {n}", f"wrong {n}a", f"wrong {n}b", f"wrong {n}c"],
                        "answer_index": 0, "explanation": "Because.", "topic": f"T{n}",
                    })
                elif kind == "true_false":
                    questions.append({
                        "type": kind, "prompt": f"Statement {n} is true.",
                        "options": ["True", "False"], "answer_index": n % 2,
                        "explanation": "Because.", "topic": f"T{n}",
                    })
                else:
                    questions.append({
                        "type": "short_answer", "prompt": f"Explain topic {n} in detail.",
                        "options": [], "answer_index": f"Model answer {n}",
                        "answer": f"Model answer {n}",
                        "rubric": "1 mark per valid point.",
                        "explanation": "Key points.", "topic": f"T{n}",
                    })
        if self.calls == 1 and self.short_first:
            questions = questions[: self.short_first]
        if self.duplicate and questions:
            questions.append(dict(questions[0]))  # duplicate prompt: must dedupe
            questions.append({"type": "multiple_choice", "prompt": "No key?",
                              "options": ["only"], "answer_index": 0})
        return json.dumps({"title": "Fake", "instructions": "Answer all.",
                           "questions": questions})


class ParsingTests(unittest.TestCase):
    def test_difficulty_and_kind_parsing_bilingual(self) -> None:
        self.assertIsNone(routing.parse_difficulty("quiz me"))
        self.assertEqual(routing.parse_difficulty("hard quiz"), "hard")
        self.assertEqual(routing.parse_difficulty("كويز صعب"), "hard")
        self.assertEqual(routing.parse_difficulty("أسئلة سهلة"), "easy")
        self.assertEqual(routing.parse_difficulty("Quiz: x — difficulty: medium"), "medium")
        self.assertEqual(routing.parse_exam_kind("midterm exam"), "midterm")
        self.assertEqual(routing.parse_exam_kind("امتحان فاينل"), "final")
        self.assertEqual(routing.parse_exam_kind("Exam: x — exam kind: final"), "final")
        self.assertIsNone(routing.parse_exam_kind("make an exam"))

    def test_mix_and_marks_exact(self) -> None:
        # Default quiz is 10 questions at every difficulty.
        self.assertEqual(routing.QUIZ_QUESTIONS, 10)
        self.assertEqual(routing.type_mix(10, "easy"),
                         {"multiple_choice": 6, "true_false": 3, "article": 1})
        self.assertEqual(routing.type_mix(10, "hard"),
                         {"multiple_choice": 4, "true_false": 2, "article": 4})
        self.assertEqual(routing.type_mix(20, "hard"),
                         {"multiple_choice": 8, "true_false": 4, "article": 8})
        for difficulty in routing.DIFFICULTIES:
            for total, cap in ((10, 10), (40, 10), (24, 25), (50, 50)):
                mix = routing.type_mix(total, difficulty)
                types = [k for k, v in mix.items() for _ in range(v)]
                marks = routing.distribute_marks(types, difficulty, cap, total)
                self.assertEqual(sum(marks), cap, (difficulty, total))
                self.assertTrue(all(m > 0 for m in marks))
        # Fewer questions than target: total scales down, never inflates.
        marks = routing.distribute_marks(["article"] * 5, "medium", 10, 10)
        self.assertEqual(sum(marks), 5)
        # 40 questions share 10 marks: a quarter mark each.
        marks = routing.distribute_marks(["multiple_choice"] * 40, "hard", 10, 40)
        self.assertEqual(marks, [0.25] * 40)


class ChoicePromptTests(unittest.TestCase):
    def test_quiz_without_difficulty_asks_with_buttons(self) -> None:
        with patch.object(quiz, "call_model") as model:
            output = quiz.run(_ctx("Quiz me on this lecture"))
        model.assert_not_called()
        self.assertEqual(output.artifact_type, "choice_prompt")
        meta = output.artifact_metadata
        self.assertEqual(meta["kind"], "quiz_difficulty")
        self.assertEqual([o["id"] for o in meta["options"]], ["easy", "medium", "hard"])
        self.assertIn("difficulty: hard", meta["options"][2]["message"])
        self.assertIn("Quiz me on this lecture", meta["options"][2]["message"])

    def test_exam_asks_kind_then_difficulty(self) -> None:
        output = exam.run(_ctx("اعمل امتحان من المحاضرات"))
        self.assertEqual(output.artifact_metadata["kind"], "exam_setup")
        self.assertEqual([o["id"] for o in output.artifact_metadata["options"]],
                         ["midterm", "final"])
        self.assertEqual(output.artifact_metadata["language"], "ar")
        output = exam.run(_ctx("Exam: make an exam — exam kind: final"))
        self.assertEqual(output.artifact_metadata["kind"], "exam_difficulty")

    def test_bare_reply_routes_back(self) -> None:
        history = [{"role": "user", "content": "quiz me"},
                   {"role": "assistant", "content": "choose the quiz difficulty"}]
        self.assertEqual(
            orchestrator.resolve_intent("hard", has_files=True, history=history), "quiz")
        self.assertEqual(routing.classify_intent("Quiz: x — difficulty: hard"), "quiz")
        self.assertEqual(routing.classify_intent("Exam: x — exam kind: final"), "exam")


class GenerationTests(unittest.TestCase):
    def test_quiz_default_10_marks_10_each_difficulty(self) -> None:
        for difficulty, expected in (("easy", (6, 3, 1)), ("medium", (5, 3, 2)),
                                     ("hard", (4, 2, 4))):
            fake = FakeModel()
            with patch.object(quiz, "call_model", fake):
                output = quiz.run(_ctx(f"Quiz me — difficulty: {difficulty}"))
            meta = output.artifact_metadata
            self.assertEqual(output.artifact_type, "quiz")
            self.assertEqual(len(meta["questions"]), 10, difficulty)
            counts = meta["type_counts"]
            self.assertEqual((counts["multiple_choice"], counts["true_false"],
                              counts["article"]), expected)
            self.assertEqual(sum(q["marks"] for q in meta["questions"]), 10)
            self.assertEqual(meta["total_marks"], 10)
            self.assertEqual(meta["difficulty"], difficulty)
            self.assertGreaterEqual(fake.calls, 2)  # small batches of 5
            self.assertTrue(all(q["marks"] < 10 for q in meta["questions"]))

    def test_quiz_top_up_after_short_and_dirty_batch(self) -> None:
        fake = FakeModel(short_first=1, duplicate=True)
        with patch.object(quiz, "call_model", fake):
            output = quiz.run(_ctx("hard quiz please"))
        questions = output.artifact_metadata["questions"]
        self.assertEqual(len(questions), 10)
        prompts = [q["prompt"] for q in questions]
        self.assertEqual(len(set(prompts)), 10)
        self.assertEqual(sum(q["marks"] for q in questions), 10)

    def test_quiz_explicit_40_reaches_40_despite_short_batches(self) -> None:
        class ShortModel(FakeModel):
            def __call__(self, ctx, prompt):
                text = super().__call__(ctx, prompt)
                data = json.loads(text)
                data["questions"] = data["questions"][:2]  # weak model: 2/batch
                return json.dumps(data)

        fake = ShortModel()
        with patch.object(quiz, "call_model", fake):
            output = quiz.run(
                _ctx("Quiz: make a quiz with 40 questions — difficulty: hard"))
        meta = output.artifact_metadata
        self.assertEqual(len(meta["questions"]), 40)
        self.assertEqual(meta["target_questions"], 40)
        self.assertEqual(sum(q["marks"] for q in meta["questions"]), 10)
        self.assertTrue(all(q["marks"] <= 0.5 for q in meta["questions"]))

    def test_count_parsing_explicit_and_choice_message(self) -> None:
        self.assertEqual(quiz.requested_count("quiz with 40 questions", default=0), 40)
        self.assertEqual(quiz.requested_count(
            "Quiz: make a 40-question quiz — difficulty: hard", default=0), 40)
        self.assertEqual(quiz.requested_count("كويز ٤٠ سؤال", default=0), 40)
        self.assertEqual(quiz.requested_count("أربعين سؤال", default=0), 40)
        self.assertEqual(quiz.requested_count("forty questions", default=0), 40)
        self.assertEqual(quiz.requested_count("Quiz me on lecture 3", default=0), 0)
        self.assertEqual(quiz.requested_count("hard quiz", default=0), 0)

    def test_salvage_truncated_batch_and_lenient_validation(self) -> None:
        good = {"type": "mcq", "question": "Salvaged?",
                "options": {"A": "A. right", "B": "B. wrong"},
                "answer": "A", "explanation": "Yes."}
        article = {"type": "article", "prompt": "Explain it.",
                   "explanation": "Key points here."}
        truncated = ('{"title": "T", "questions": [' + json.dumps(good) + ", "
                     + json.dumps(article) + ', {"type": "multiple_cho')
        title, raw = quiz._extract_questions(truncated)
        self.assertEqual(len(raw), 2)
        normalized = [quiz._normalize_question(q, i + 1) for i, q in enumerate(raw)]
        self.assertTrue(all(normalized))
        self.assertEqual(normalized[0]["options"], ["right", "wrong"])
        self.assertEqual(normalized[0]["answer_index"], 0)
        self.assertEqual(normalized[1]["answer_index"], "Key points here.")
        # Answer text not among options is repaired into an option.
        repaired = quiz._normalize_question(
            {"type": "multiple_choice", "prompt": "Pick?",
             "options": ["x", "y", "z", "w"], "answer": "the real one"}, 1)
        self.assertEqual(repaired["options"][repaired["answer_index"]],
                         "the real one")

    def test_midterm_24_questions_25_marks(self) -> None:
        fake = FakeModel()
        with patch.object(exam, "call_model", fake):
            output = exam.run(_ctx("midterm exam, medium difficulty"))
        meta = output.artifact_metadata
        self.assertEqual(meta["question_count"], 24)
        self.assertEqual(meta["total_marks"], 25)
        self.assertEqual(meta["exam_kind"], "midterm")
        self.assertEqual(sum(s["marks"] for s in meta["sections"]), 25)
        self.assertEqual([len(s["questions"]) for s in meta["sections"]], [12, 6, 6])

    def test_final_50_questions_50_marks_hard(self) -> None:
        fake = FakeModel(short_first=5)
        with patch.object(exam, "call_model", fake):
            output = exam.run(_ctx("final exam — difficulty: hard"))
        meta = output.artifact_metadata
        self.assertEqual(meta["question_count"], 50)
        self.assertEqual(meta["total_marks"], 50)
        self.assertEqual(meta["duration_minutes"], 120)
        all_questions = [q for s in meta["sections"] for q in s["questions"]]
        self.assertEqual(sum(q["marks"] for q in all_questions), 50)
        self.assertTrue(all(q["marks"] > 0 for q in all_questions))
        # Article questions carry more marks than true/false at hard level.
        article = [q["marks"] for q in all_questions if q["type"] == "short_answer"]
        tf = [q["marks"] for q in all_questions if q["type"] == "true_false"]
        self.assertGreater(min(article), max(tf))

    def test_quiz_grading_weighted_by_marks(self) -> None:
        fake = FakeModel()
        with patch.object(quiz, "call_model", fake):
            output = quiz.run(_ctx("easy quiz"))
        artifact = {"id": "a1", "metadata": output.artifact_metadata}
        answers = {}
        for question in output.artifact_metadata["questions"]:
            answers[question["id"]] = (
                question["answer_index"] if question["type"] != "short_answer"
                else question["answer_index"])
        result = grading.grade_quiz(artifact, answers)
        self.assertEqual(result["total_marks"], 10)
        self.assertEqual(result["awarded_marks"], 10)
        self.assertEqual(result["percent"], 100)


if __name__ == "__main__":
    unittest.main()
