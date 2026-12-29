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
MAX_QUESTIONS = 20  # full quiz size; marks cap lives in routing
_ALLOWED_TYPES = {"multiple_choice", "true_false", "short_answer", "fill_blank"}


_NUMBER_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
    "واحد": 1, "اثنين": 2, "اثنان": 2, "ثلاثة": 3, "ثلاث": 3, "أربعة": 4,
    "اربعة": 4, "أربع": 4, "خمسة": 5, "خمس": 5, "ستة": 6, "ست": 6,
    "سبعة": 7, "سبع": 7, "ثمانية": 8, "ثماني": 8, "تسعة": 9, "تسع": 9, "عشرة": 10, "عشر": 10,
}
_DIGIT_TRANSLATION = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


def requested_count(message: str, default: int = 4) -> int:
    """Question count from digits (incl. Arabic-Indic) or number words."""

    text = str(message or "").translate(_DIGIT_TRANSLATION)
    count = parse_count(text, default=0)
    if not count:
        words = "|".join(sorted(_NUMBER_WORDS, key=len, reverse=True))
        match = re.search(
            rf"\b({words})\s+(?:questions?|mcqs?|items?|أسئلة|اسئلة|سؤال)\b",
            text,
            re.IGNORECASE,
        )
        if match:
            count = _NUMBER_WORDS[match.group(1).casefold()]
    if not count and not default:
        return 0  # caller wants to know no count was stated
    return max(1, min(MAX_QUESTIONS, count or default))


def _normalize_question(raw: Any, index: int) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    prompt = str(raw.get("prompt") or raw.get("question") or "").strip()
    if not prompt:
        return None
    question_type = str(raw.get("type") or "multiple_choice").strip().lower()
    if question_type not in _ALLOWED_TYPES:
        question_type = "multiple_choice"
    raw_options = raw.get("options") if isinstance(raw.get("options"), list) else []
    answer = str(raw.get("answer") or "").strip()
    options: list[str] = []
    answer_index: Any = None
    if question_type in {"multiple_choice", "true_false"}:
        seen: set[str] = set()
        for option in raw_options:
            text = str(option).strip()
            key = normalize_answer_text(text)
            if text and key not in seen:
                seen.add(key)
                options.append(text)
        original = resolve_answer_index(
            [str(option) for option in raw_options], raw.get("answer_index"), answer
        )
        if original is not None:
            answer = str(raw_options[original]).strip()
        if question_type == "true_false":
            options = ["True", "False"]
        answer_index = resolve_answer_index(options, None, answer)
        if answer_index is None and question_type == "true_false" \
                and isinstance(raw.get("answer_index"), int) \
                and not isinstance(raw.get("answer_index"), bool) \
                and raw["answer_index"] in (0, 1):
            answer_index = raw["answer_index"]
        if len(options) < 2 or answer_index is None:
            return None
    else:
        expected = answer or (
            raw.get("answer_index") if isinstance(raw.get("answer_index"), str) else ""
        )
        answer_index = str(expected or "").strip()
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



_BATCH_SIZE = 10
_MAX_ROUNDS = 4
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
    return AgentOutput(
        agent=AGENT_ID,
        content=(
            "قبل ما أعمل الكويز، اختار **مستوى صعوبة الكويز** 👇\n"
            "هيبقى 20 سؤال (اختيار من متعدد + صح/غلط + أسئلة مقالية) من 10 درجات."
            if arabic else
            "Before I build your quiz, choose the **quiz difficulty** 👇\n"
            "It will be 20 questions (MCQ + true/false + article) out of 10 marks."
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
    empty_rounds = 0

    for round_index in range(_MAX_ROUNDS):
        have = {kind: sum(1 for q in accepted if _mix_key(q["type"]) == kind)
                for kind in quota}
        needed = {kind: quota[kind] - have[kind] for kind in quota if quota[kind] > have[kind]}
        if not needed:
            break
        # Cap each batch, keeping the type proportions of what is missing.
        batch_total = min(_BATCH_SIZE, sum(needed.values()))
        if sum(needed.values()) > batch_total:
            scaled = type_mix(batch_total, difficulty)
            needed = {kind: min(needed.get(kind, 0), scaled.get(kind, 0)) for kind in needed}
            while sum(needed.values()) < batch_total:  # top up largest gap
                kind = max(needed, key=lambda k: quota[k] - have[k] - needed[k])
                if quota[kind] - have[kind] - needed[k] <= 0:
                    break
                needed[kind] += 1
            needed = {k: v for k, v in needed.items() if v}
        chunks = ctx.retrieved[round_index % planned_rounds::planned_rounds] or ctx.retrieved
        batch_ctx = replace(ctx, retrieved=chunks)
        prompt = render_prompt(
            "quiz",
            message=request,
            difficulty_guidance=DIFFICULTY_PROFILES[difficulty]["guidance"],
            batch_spec=_batch_spec(needed, difficulty, total),
            file_names=", ".join(str(f.get("name")) for f in ctx.files),
            context=excerpt_context(batch_ctx, max_chars=10000),
            avoid_list="\n".join(f"- {q['prompt'][:120]}" for q in accepted[-30:])
                       or "(none yet)",
        )
        try:
            raw_text = call_model(ctx, prompt)
        except AgentUnavailable as exc:
            if not accepted:
                return unavailable_output(AGENT_ID, str(exc), "Quiz generation failed")
            break
        data = parse_json_object(raw_text) or {}
        title = title or str(data.get("title") or "").strip()
        added = 0
        for raw in data.get("questions") or []:
            question = _normalize_question(raw, len(accepted) + 1)
            if question is None:
                continue
            kind = _mix_key(question["type"])
            have_now = sum(1 for q in accepted if _mix_key(q["type"]) == kind)
            key = normalize_answer_text(question["prompt"])
            if have_now >= quota[kind] or key in seen_prompts:
                continue
            seen_prompts.add(key)
            question["id"] = f"q{len(accepted) + 1}"
            question["difficulty"] = difficulty
            accepted.append(question)
            added += 1
            if len(accepted) >= total:
                break
        empty_rounds = empty_rounds + 1 if added == 0 else 0
        if empty_rounds >= 2:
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
