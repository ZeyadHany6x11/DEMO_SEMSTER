"""Quiz agent: structured, interactive practice quizzes."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import re

from ..grading import normalize_answer_text, resolve_answer_index
from ..prompts import render_prompt
from .base import (
    AgentContext,
    AgentOutput,
    AgentUnavailable,
    call_model,
    citations_for,
    ensure_grounded_or_refuse,
    excerpt_context,
    parse_json_object,
    unavailable_output,
)
from .routing import (
    DIFFICULTY_PROFILES,
    QUIZ_MARKS_CAP,
    QUIZ_QUESTIONS,
    difficulty_choice,
    distribute_marks,
    is_arabic,
    parse_count,
    parse_difficulty,
    pending_request_from_history,
    type_mix,
)

AGENT_ID = "quiz"
MAX_QUESTIONS = 60  # explicit counts honored up to here; default is QUIZ_QUESTIONS (10)
_ALLOWED_TYPES = {"multiple_choice", "true_false", "short_answer", "fill_blank"}


_NUMBER_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
    "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
    "واحد": 1, "اثنين": 2, "اثنان": 2, "ثلاثة": 3, "ثلاث": 3, "أربعة": 4,
    "اربعة": 4, "أربع": 4, "خمسة": 5, "خمس": 5, "ستة": 6, "ست": 6,
    "سبعة": 7, "سبع": 7, "ثمانية": 8, "ثماني": 8, "تسعة": 9, "تسع": 9, "عشرة": 10, "عشر": 10,
    "عشرين": 20, "عشرون": 20, "ثلاثين": 30, "ثلاثون": 30, "أربعين": 40,
    "اربعين": 40, "أربعون": 40, "خمسين": 50, "خمسون": 50, "ستين": 60, "ستون": 60,
}
_DIGIT_TRANSLATION = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


def requested_count(message: str, default: int = 4) -> int:
    """Explicit question count (EN/AR digits or words), else ``default``.

    Understands "40 questions", "40-question quiz", "quiz with 40",
    "كويز ٤٠ سؤال", "أربعين سؤال", and the choice-button follow-up
    "Quiz: <original request> — difficulty: hard" (the count lives in the
    original request). Lecture/chapter numbers are not counts: a number
    only counts next to a question word or right after quiz/كويز.
    """

    text = str(message or "").translate(_DIGIT_TRANSLATION)
    count = parse_count(text, default=0)
    if not count:
        match = re.search(
            r"(\d+)[-\s]*(?:questions?|سؤال|أسئلة|اسئلة)|(?:quiz|كويز)\s+(?:with|of|containing|فيه|من)?\s*(\d+)\b",
            text, re.IGNORECASE)
        if match:
            count = int(next(g for g in match.groups() if g))
    if not count:
        words = "|".join(sorted(_NUMBER_WORDS, key=len, reverse=True))
        match = re.search(
            rf"\b({words})\s+(?:questions?|mcqs?|items?|أسئلة|اسئلة|سؤال)\b",
            text,
            re.IGNORECASE,
        )
        if match:
            count = _NUMBER_WORDS[match.group(1).casefold()]
    if count and not (1 <= count <= MAX_QUESTIONS):
        count = 0
    if not count and not default:
        return 0  # caller wants to know no count was stated
    return max(1, min(MAX_QUESTIONS, count or default))


_TYPE_ALIASES = {
    "multiple_choice": "multiple_choice", "mcq": "multiple_choice",
    "multiple-choice": "multiple_choice", "choice": "multiple_choice",
    "true_false": "true_false", "true/false": "true_false", "tf": "true_false",
    "true or false": "true_false",
    "short_answer": "short_answer", "article": "short_answer",
    "essay": "short_answer", "open_ended": "short_answer",
    "open-ended": "short_answer", "written": "short_answer",
    "fill_blank": "fill_blank", "fill-in-the-blank": "fill_blank",
}


def _clean_option(text: str) -> str:
    return re.sub(r"^\s*(?:[A-Da-dأ-د]\s*[.)\-:])\s*", "", str(text)).strip()


def _raw_options(raw: dict[str, Any]) -> list[str]:
    options = raw.get("options") or raw.get("choices") or []
    if isinstance(options, dict):  # {"A": "...", "B": "..."}
        options = [options[key] for key in sorted(options)]
    if not isinstance(options, list):
        return []
    return [_clean_option(option) for option in options if str(option).strip()]


def _normalize_question(raw: Any, index: int) -> dict[str, Any] | None:
    """Lenient validation: repair what a weak model commonly gets wrong.

    Accepts type aliases, options as a dict, "A. text" prefixes, answer as
    letter/text/bool, 1-based answer_index, and an answer text that is not
    verbatim in the options (it is inserted as the correct option). Only a
    question with no prompt or no recoverable answer is dropped.
    """

    if not isinstance(raw, dict):
        return None
    prompt = str(raw.get("prompt") or raw.get("question") or raw.get("text") or "").strip()
    if not prompt:
        return None
    question_type = _TYPE_ALIASES.get(
        str(raw.get("type") or "multiple_choice").strip().lower(), "multiple_choice")
    raw_options = _raw_options(raw)
    answer_raw = raw.get("answer", raw.get("correct_answer", ""))
    if isinstance(answer_raw, bool):
        answer = "True" if answer_raw else "False"
    else:
        answer = _clean_option(str(answer_raw or ""))
    options: list[str] = []
    answer_index: Any = None
    if question_type in {"multiple_choice", "true_false"}:
        seen: set[str] = set()
        for option in raw_options:
            key = normalize_answer_text(option)
            if option and key not in seen:
                seen.add(key)
                options.append(option)
        original = resolve_answer_index(raw_options, raw.get("answer_index"), answer)
        if original is not None and original < len(raw_options):
            answer = raw_options[original]
        elif isinstance(raw.get("answer_index"), int) \
                and not isinstance(raw.get("answer_index"), bool) \
                and raw["answer_index"] == len(raw_options) and raw_options:
            answer = raw_options[-1]  # 1-based index pointing at last option
        if question_type == "true_false":
            options = ["True", "False"]
            lowered = normalize_answer_text(answer)
            if lowered in {"true", "صح", "صحيح", "yes"}:
                answer = "True"
            elif lowered in {"false", "خطأ", "غلط", "no"}:
                answer = "False"
        answer_index = resolve_answer_index(options, None, answer)
        if answer_index is None and answer and len(options) >= 2 \
                and question_type == "multiple_choice":
            # Answer text present but not among options: make it an option.
            if len(options) < 4:
                options.append(answer)
            else:
                options[-1] = answer
            answer_index = len(options) - 1
        if answer_index is None and question_type == "true_false" \
                and isinstance(raw.get("answer_index"), int) \
                and not isinstance(raw.get("answer_index"), bool) \
                and raw["answer_index"] in (0, 1):
            answer_index = raw["answer_index"]
        if len(options) < 2 or answer_index is None:
            return None
    else:
        expected = answer or str(raw.get("model_answer") or raw.get("rubric")
                                 or raw.get("explanation") or "").strip()
        if not expected and isinstance(raw.get("answer_index"), str):
            expected = raw["answer_index"].strip()
        answer_index = expected
        if not answer_index:
            return None
    difficulty = str(raw.get("difficulty") or "medium").strip().lower()
    if difficulty not in {"easy", "medium", "hard"}:
        difficulty = "medium"
    return {
        "id": str(raw.get("id") or f"q{index}"),
        "type": question_type,
        "prompt": prompt,
        "options": options,
        "answer_index": answer_index,
        "explanation": str(raw.get("explanation") or "").strip(),
        "topic": str(raw.get("topic") or "").strip(),
        "difficulty": difficulty,
    }


def _extract_questions(raw_text: str) -> tuple[str, list[Any]]:
    """Salvage questions from a weak model's reply, even truncated JSON.

    A batch of hard questions often truncates at max_tokens: the outer
    object never closes, so strict parsing finds only an inner question
    object and the whole batch is lost. Here every complete question
    object in the text is recovered individually.
    """

    import json as _json

    data = parse_json_object(raw_text) or {}
    title = str(data.get("title") or "").strip()
    questions = data.get("questions")
    if isinstance(questions, list) and questions:
        return title, questions
    if isinstance(questions, dict):
        return title, list(questions.values())
    # Truncated/malformed (or strict parse found only one inner question
    # object): scan for every complete {...} question object.
    salvaged: list[Any] = []
    decoder = _json.JSONDecoder()
    text = raw_text or ""
    index = 0
    while index < len(text):
        start = text.find("{", index)
        if start < 0:
            break
        try:
            value, end = decoder.raw_decode(text[start:])
        except _json.JSONDecodeError:
            index = start + 1
            continue
        index = start + max(end, 1)
        if isinstance(value, dict) and (value.get("prompt") or value.get("question")):
            salvaged.append(value)
        elif isinstance(value, dict) and isinstance(value.get("questions"), list):
            salvaged.extend(value["questions"])
    if not salvaged and (data.get("prompt") or data.get("question")):
        salvaged = [data]
    return title, salvaged


# Small batches: a weak model truncates/mangles a 10-question hard batch,
# but reliably returns 5. Rounds scale with the target so 40 questions get
# enough top-up attempts; simplified MCQ-only fallback rounds run last.
_BATCH_SIZE = 5
_FALLBACK_ROUNDS = 4
_TYPE_LABELS = {"multiple_choice": "multiple_choice (MCQ, 4 options)",
                "true_false": "true_false",
                "article": "short_answer (article/written answer)"}


def _mix_key(question_type: str) -> str:
    return question_type if question_type in {"multiple_choice", "true_false"} else "article"


def _batch_spec(needed: dict[str, int], difficulty: str, total: int) -> str:
    lines = [f"Generate exactly {sum(needed.values())} NEW questions "
             f"(quiz total will be {total}, difficulty: {difficulty}):"]
    for kind, count in needed.items():
        if count:
            lines.append(f"- {count} x {_TYPE_LABELS[kind]}")
    return "\n".join(lines)


def _choice_output(ctx: AgentContext, pending: str) -> AgentOutput:
    arabic = is_arabic(pending)
    count = requested_count(pending, default=0) or QUIZ_QUESTIONS
    return AgentOutput(
        agent=AGENT_ID,
        content=(
            "قبل ما أعمل الكويز، اختار **مستوى صعوبة الكويز** 👇\n"
            f"هيبقى {count} سؤال (اختيار من متعدد + صح/غلط + أسئلة مقالية) من 10 درجات."
            if arabic else
            "Before I build your quiz, choose the **quiz difficulty** 👇\n"
            f"It will be {count} questions (MCQ + true/false + article) out of 10 marks."
        ),
        tool_label="Waiting for difficulty choice",
        artifact_type="choice_prompt",
        artifact_title="Quiz difficulty" if not arabic else "مستوى صعوبة الكويز",
        artifact_metadata=difficulty_choice(AGENT_ID, pending),
    )


def run(ctx: AgentContext) -> AgentOutput:
    if not ctx.files:
        return AgentOutput(
            agent=AGENT_ID,
            content=(
                "Select a file from **Study context** first, then ask me to quiz you. "
                "I build questions only from your selected material."
            ),
            tool_label="Waiting for a file",
            tool_status="error",
        )
    difficulty = parse_difficulty(ctx.message)
    if difficulty is None:
        return _choice_output(ctx, ctx.message.strip())
    refusal = ensure_grounded_or_refuse(ctx, AGENT_ID, "Searched your files for quiz topics")
    if refusal is not None:
        return refusal

    # A bare typed reply ("hard") inherits the original request's topic/count.
    request = ctx.message
    if len(request.strip()) <= 30:
        request = pending_request_from_history(ctx.history, AGENT_ID) or request
    explicit = requested_count(request, default=0)
    total = explicit if explicit else QUIZ_QUESTIONS
    quota = type_mix(total, difficulty)
    accepted: list[dict[str, Any]] = []
    seen_prompts: set[str] = set()
    title = ""
    planned_rounds = max(1, -(-total // _BATCH_SIZE))
    max_rounds = planned_rounds * 3 + 4
    empty_rounds = 0
    fallback = False  # simplified MCQ-only batches, quota ignored

    for round_index in range(max_rounds + _FALLBACK_ROUNDS):
        if len(accepted) >= total:
            break
        if round_index >= max_rounds:
            fallback = True
        have = {kind: sum(1 for q in accepted if _mix_key(q["type"]) == kind)
                for kind in quota}
        if fallback:
            needed = {"multiple_choice": min(_BATCH_SIZE, total - len(accepted))}
        else:
            needed = {kind: quota[kind] - have[kind]
                      for kind in quota if quota[kind] > have[kind]}
            if not needed:
                break
            batch_total = min(_BATCH_SIZE, sum(needed.values()))
            if sum(needed.values()) > batch_total:
                scaled = type_mix(batch_total, difficulty)
                needed = {kind: min(needed.get(kind, 0), scaled.get(kind, 0))
                          for kind in needed}
                while sum(needed.values()) < batch_total:
                    kind = max(needed, key=lambda k: quota[k] - have[k] - needed[k])
                    if quota[kind] - have[kind] - needed[kind] <= 0:
                        break
                    needed[kind] += 1
                needed = {k: v for k, v in needed.items() if v}
        # Rotate through the material so rounds cover different topics.
        if ctx.retrieved:
            start_at = (round_index * 4) % len(ctx.retrieved)
            chunks = (ctx.retrieved[start_at:] + ctx.retrieved[:start_at])[:8]
        else:
            chunks = ctx.retrieved
        batch_ctx = replace(ctx, retrieved=chunks)
        prompt = render_prompt(
            "quiz",
            message=request,
            difficulty_guidance=DIFFICULTY_PROFILES[difficulty]["guidance"],
            batch_spec=_batch_spec(needed, difficulty, total),
            file_names=", ".join(str(f.get("name")) for f in ctx.files),
            context=excerpt_context(batch_ctx, max_chars=6000),
            avoid_list="\n".join(f"- {q['prompt'][:100]}" for q in accepted[-20:])
                       or "(none yet)",
        )
        try:
            raw_text = call_model(ctx, prompt)
        except AgentUnavailable as exc:
            if not accepted and round_index >= 2:
                return unavailable_output(AGENT_ID, str(exc), "Quiz generation failed")
            if accepted and fallback:
                break
            empty_rounds += 1
            if empty_rounds >= 3 and not fallback:
                fallback = True
                empty_rounds = 0
            continue
        batch_title, raw_questions = _extract_questions(raw_text)
        title = title or batch_title
        added = 0
        for raw in raw_questions:
            question = _normalize_question(raw, len(accepted) + 1)
            if question is None:
                continue
            kind = _mix_key(question["type"])
            have_now = sum(1 for q in accepted if _mix_key(q["type"]) == kind)
            key = normalize_answer_text(question["prompt"])
            if key in seen_prompts:
                continue
            if not fallback and have_now >= quota[kind]:
                continue
            seen_prompts.add(key)
            question["id"] = f"q{len(accepted) + 1}"
            question["difficulty"] = difficulty
            accepted.append(question)
            added += 1
            if len(accepted) >= total:
                break
        if added:
            empty_rounds = 0
        else:
            empty_rounds += 1
            if empty_rounds >= 3 and not fallback:
                fallback = True  # simplify: MCQ-only, quota ignored
                empty_rounds = 0
            elif empty_rounds >= 3 and fallback:
                break

    if not accepted:
        return AgentOutput(
            agent=AGENT_ID,
            content="I could not build valid quiz questions from the selected material. Try a more specific topic or another file.",
            tool_label="Quiz generation failed",
            tool_status="error",
            error="The model response did not contain valid quiz questions.",
        )

    # Order MCQ -> true/false -> article, then deterministic marks (cap 10).
    order = {"multiple_choice": 0, "true_false": 1, "article": 2}
    accepted.sort(key=lambda q: order[_mix_key(q["type"])])
    marks = distribute_marks([_mix_key(q["type"]) for q in accepted],
                             difficulty, QUIZ_MARKS_CAP, total)
    for index, (question, mark) in enumerate(zip(accepted, marks), start=1):
        question["id"] = f"q{index}"
        question["marks"] = int(mark) if float(mark).is_integer() else mark
    total_marks = round(sum(marks), 2)
    if float(total_marks).is_integer():
        total_marks = int(total_marks)
    file_names = ", ".join(str(file.get("name")) for file in ctx.files)
    title = title or f"Quiz — {ctx.files[0].get('name')}"
    counts = {kind: sum(1 for q in accepted if _mix_key(q["type"]) == kind) for kind in quota}
    arabic = is_arabic(request)
    profile = DIFFICULTY_PROFILES[difficulty]
    note = "" if len(accepted) >= total else (
        f" (المادة المتاحة مكفتش {total} سؤال كاملين)" if arabic
        else f" (the material supported {len(accepted)} of {total} questions)")
    content = (
        f"كويز **{profile['label_ar']}** جاهز من **{file_names}**: {len(accepted)} سؤال "
        f"({counts['multiple_choice']} اختيار من متعدد، {counts['true_false']} صح/غلط، "
        f"{counts['article']} مقالي) من **{total_marks} درجات**{note}. جاوب واحد واحد — الشرح بيظهر بعد ما تختار."
        if arabic else
        f"Your **{profile['label_en'].lower()}** quiz on **{file_names}** is ready: "
        f"{len(accepted)} questions ({counts['multiple_choice']} MCQ, "
        f"{counts['true_false']} true/false, {counts['article']} article) "
        f"out of **{total_marks} marks**{note}. Answer them one at a time — "
        "the explanation appears after you choose."
    )
    return AgentOutput(
        agent=AGENT_ID,
        content=content,
        citations=citations_for(ctx.retrieved),
        tool_label="Prepared a quiz",
        artifact_type="quiz",
        artifact_title=title,
        artifact_metadata={
            "title": title,
            "questions": accepted,
            "difficulty": difficulty,
            "total_marks": total_marks,
            "marks_cap": QUIZ_MARKS_CAP,
            "question_count": len(accepted),
            "target_questions": total,
            "type_counts": counts,
            "file_ids": [str(file["id"]) for file in ctx.files],
            "file_names": [str(file.get("name")) for file in ctx.files],
        },
    )
