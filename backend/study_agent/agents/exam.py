"""Exam agent: structured exam generation with rubrics."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from ..grading import normalize_answer_text, resolve_answer_index
from .routing import (
    DIFFICULTY_PROFILES,
    EXAM_SHAPES,
    difficulty_choice,
    distribute_marks,
    exam_kind_choice,
    is_arabic,
    parse_difficulty,
    parse_exam_kind,
    pending_request_from_history,
    type_mix,
)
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

AGENT_ID = "exam"
_ALLOWED_TYPES = {"multiple_choice", "true_false", "short_answer", "essay", "problem"}


def _dedupe_options(raw_options: Any) -> list[str]:
    options: list[str] = []
    seen: set[str] = set()
    if isinstance(raw_options, list):
        for option in raw_options:
            text = str(option).strip()
            key = normalize_answer_text(text)
            if text and key not in seen:
                seen.add(key)
                options.append(text)
    return options


def _normalize_question(raw: Any, section_index: int, index: int) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    prompt = str(raw.get("prompt") or raw.get("question") or "").strip()
    if not prompt:
        return None
    question_type = str(raw.get("type") or "short_answer").strip().lower()
    if question_type not in _ALLOWED_TYPES:
        question_type = "short_answer"
    answer = str(raw.get("answer") or "").strip()
    rubric = str(raw.get("rubric") or "").strip()
    options: list[str] = []
    answer_index: int | None = None
    if question_type in {"multiple_choice", "true_false"}:
        options = _dedupe_options(raw.get("options"))
        if question_type == "true_false":
            # Canonical options; the key is resolved from index/letter/text
            # (including True/False and Arabic equivalents) below.
            raw_options = raw.get("options") if isinstance(raw.get("options"), list) else []
            answer_index = resolve_answer_index(
                [str(option) for option in raw_options], raw.get("answer_index"), answer
            )
            if answer_index is not None and answer_index < len(raw_options):
                answer = str(raw_options[answer_index])
            options = ["True", "False"]
            answer_index = resolve_answer_index(options, None, answer)
            if answer_index is None and isinstance(raw.get("answer_index"), int) \
                    and not isinstance(raw.get("answer_index"), bool) \
                    and raw["answer_index"] in (0, 1):
                answer_index = raw["answer_index"]
        else:
            # Resolve against the model's original option order first, then
            # map through de-duplication so duplicate options cannot shift
            # the key onto the wrong choice.
            raw_options = raw.get("options") if isinstance(raw.get("options"), list) else []
            original = resolve_answer_index(
                [str(option) for option in raw_options], raw.get("answer_index"), answer
            )
            if original is not None:
                answer = str(raw_options[original]).strip()
            answer_index = resolve_answer_index(options, None, answer)
        if len(options) < 2 or answer_index is None:
            return None  # ungradeable objective question: drop, never guess
        answer = options[answer_index]
    else:
        if not answer and not rubric:
            return None  # nothing to grade an open answer against
    raw_marks = raw.get("marks")
    try:
        marks_value = float(raw_marks) if not isinstance(raw_marks, bool) else 0.0
    except (TypeError, ValueError):
        marks_value = 0.0
    if marks_value <= 0:
        marks_value = 5.0 if question_type in {"multiple_choice", "true_false"} else 10.0
    marks: int | float = int(marks_value) if marks_value.is_integer() else round(marks_value, 2)
    return {
        "id": str(raw.get("id") or f"s{section_index}q{index}"),
        "type": question_type,
        "prompt": prompt,
        "options": options,
        "answer_index": answer_index,
        "answer": answer,
        "marks": marks,
        "rubric": rubric,
    }


def _normalize_sections(raw_sections: Any) -> list[dict[str, Any]]:
    sections: list[dict[str, Any]] = []
    if not isinstance(raw_sections, list):
        return sections
    seen_ids: set[str] = set()
    for section_index, raw_section in enumerate(raw_sections[:6], start=1):
        if not isinstance(raw_section, dict):
            continue
        raw_questions = raw_section.get("questions")
        if not isinstance(raw_questions, list):
            continue
        questions: list[dict[str, Any]] = []
        for index, raw_question in enumerate(raw_questions[:12], start=1):
            normalized = _normalize_question(raw_question, section_index, index)
            if normalized is None:
                continue
            if normalized["id"] in seen_ids:
                suffix = index
                while f"s{section_index}q{suffix}" in seen_ids:
                    suffix += 1
                normalized["id"] = f"s{section_index}q{suffix}"
            seen_ids.add(normalized["id"])
            questions.append(normalized)
        if not questions:
            continue
        # Section marks are always the computed sum of question marks; a
        # model-supplied section total that disagrees would corrupt grading.
        computed = sum(float(question["marks"]) for question in questions)
        sections.append(
            {
                "title": str(raw_section.get("title") or f"Section {section_index}").strip(),
                "marks": int(computed) if computed.is_integer() else round(computed, 2),
                "questions": questions,
            }
        )
    return sections



_BATCH_SIZE = 10
_SECTION_TITLES = {
    "multiple_choice": ("Section A — Multiple Choice", "القسم أ — اختيار من متعدد"),
    "true_false": ("Section B — True / False", "القسم ب — صح / غلط"),
    "article": ("Section C — Article Questions", "القسم ج — أسئلة مقالية"),
}
_TYPE_LABELS = {"multiple_choice": "multiple_choice (MCQ, 4 options)",
                "true_false": "true_false",
                "article": "article (short_answer/essay/problem with model answer + rubric)"}


def _mix_key(question_type: str) -> str:
    return question_type if question_type in {"multiple_choice", "true_false"} else "article"


def _choice_output(pending: str, metadata: dict, arabic_text: str, english_text: str,
                   title_en: str, title_ar: str) -> AgentOutput:
    arabic = is_arabic(pending)
    return AgentOutput(
        agent=AGENT_ID,
        content=arabic_text if arabic else english_text,
        tool_label="Waiting for exam setup choice",
        artifact_type="choice_prompt",
        artifact_title=title_ar if arabic else title_en,
        artifact_metadata=metadata,
    )


def run(ctx: AgentContext) -> AgentOutput:
    if not ctx.files:
        return AgentOutput(
            agent=AGENT_ID,
            content=(
                "Select one or more files from **Study context** first, then ask me to create an exam. "
                "I generate papers only from your selected material."
            ),
            tool_label="Waiting for a file",
            tool_status="error",
        )
    kind = parse_exam_kind(ctx.message)
    difficulty = parse_difficulty(ctx.message)
    if kind is None:
        return _choice_output(
            ctx.message.strip(), exam_kind_choice(ctx.message.strip()),
            "قبل ما أعمل الامتحان: ده **ميدتيرم** ولا **فاينل**؟ 👇",
            "Before I build the exam: is it a **midterm** or a **final**? 👇",
            "Midterm or final?", "ميدتيرم ولا فاينل؟")
    if difficulty is None:
        return _choice_output(
            ctx.message.strip(), difficulty_choice(AGENT_ID, ctx.message.strip()),
            "تمام، واختار **مستوى صعوبة الامتحان** 👇",
            "Got it — now choose the **exam difficulty** 👇",
            "Exam difficulty", "مستوى صعوبة الامتحان")
    refusal = ensure_grounded_or_refuse(ctx, AGENT_ID, "Searched your files for exam topics")
    if refusal is not None:
        return refusal

    request = ctx.message
    if len(request.strip()) <= 30:
        request = pending_request_from_history(ctx.history, AGENT_ID) or request
    shape = EXAM_SHAPES[kind]
    total = int(shape["questions"])
    cap = float(shape["marks_cap"])
    quota = type_mix(total, difficulty)
    accepted: list[dict[str, Any]] = []
    seen_prompts: set[str] = set()
    title = ""
    instructions = ""
    planned_rounds = max(1, -(-total // _BATCH_SIZE))
    max_rounds = planned_rounds + 3
    empty_rounds = 0
    arabic = is_arabic(request)

    for round_index in range(max_rounds):
        have = {k: sum(1 for q in accepted if _mix_key(q["type"]) == k) for k in quota}
        needed = {k: quota[k] - have[k] for k in quota if quota[k] > have[k]}
        if not needed:
            break
        batch_total = min(_BATCH_SIZE, sum(needed.values()))
        if sum(needed.values()) > batch_total:
            scaled = type_mix(batch_total, difficulty)
            needed = {k: min(needed.get(k, 0), scaled.get(k, 0)) for k in needed}
            while sum(needed.values()) < batch_total:
                key = max(needed, key=lambda k: quota[k] - have[k] - needed[k])
                if quota[key] - have[key] - needed[key] <= 0:
                    break
                needed[key] += 1
            needed = {k: v for k, v in needed.items() if v}
        batch_spec = "\n".join(
            [f"Generate exactly {sum(needed.values())} NEW questions "
             f"({kind} paper total: {total} questions, {int(cap)} marks, "
             f"difficulty: {difficulty}):"]
            + [f"- {count} x {_TYPE_LABELS[k]}" for k, count in needed.items() if count])
        chunks = ctx.retrieved[round_index % planned_rounds::planned_rounds] or ctx.retrieved
        prompt = render_prompt(
            "exam",
            message=request,
            exam_setup=(f"{shape['label_en']} exam: {total} questions, {int(cap)} marks total, "
                        f"{shape['duration_minutes']} minutes. "
                        + ("Cover the whole course material with varied topics."
                           if kind == "final" else
                           "Focus on the core topics covered so far.")),
            difficulty_guidance=DIFFICULTY_PROFILES[difficulty]["guidance"],
            batch_spec=batch_spec,
            file_names=", ".join(str(f.get("name")) for f in ctx.files),
            context=excerpt_context(replace(ctx, retrieved=chunks), max_chars=10000),
            avoid_list="\n".join(f"- {q['prompt'][:120]}" for q in accepted[-30:])
                       or "(none yet)",
        )
        try:
            raw_text = call_model(ctx, prompt)
        except AgentUnavailable as exc:
            if not accepted:
                return unavailable_output(AGENT_ID, str(exc), "Exam generation failed")
            break
        data = parse_json_object(raw_text) or {}
        title = title or str(data.get("title") or "").strip()
        instructions = instructions or str(data.get("instructions") or "").strip()
        raw_questions = data.get("questions")
        if not isinstance(raw_questions, list):  # tolerate sectioned replies
            raw_questions = [q for section in data.get("sections") or []
                             if isinstance(section, dict)
                             for q in section.get("questions") or []]
        added = 0
        for raw in raw_questions:
            question = _normalize_question(raw, 1, len(accepted) + 1)
            if question is None:
                continue
            key_kind = _mix_key(question["type"])
            have_now = sum(1 for q in accepted if _mix_key(q["type"]) == key_kind)
            key = normalize_answer_text(question["prompt"])
            if have_now >= quota[key_kind] or key in seen_prompts:
                continue
            seen_prompts.add(key)
            question["topic"] = str(raw.get("topic") or "").strip() if isinstance(raw, dict) else ""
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
            content="The exam response did not contain usable questions. Please retry.",
            tool_label="Exam generation failed",
            tool_status="error",
            error="No valid exam questions were produced.",
        )

    order = {"multiple_choice": 0, "true_false": 1, "article": 2}
    accepted.sort(key=lambda q: order[_mix_key(q["type"])])
    marks = distribute_marks([_mix_key(q["type"]) for q in accepted], difficulty, cap, total)
    for question, mark in zip(accepted, marks):
        question["marks"] = int(mark) if float(mark).is_integer() else mark
    sections: list[dict[str, Any]] = []
    for kind_key in ("multiple_choice", "true_false", "article"):
        questions = [q for q in accepted if _mix_key(q["type"]) == kind_key]
        if not questions:
            continue
        section_marks = round(sum(float(q["marks"]) for q in questions), 2)
        sections.append({
            "title": _SECTION_TITLES[kind_key][1 if arabic else 0],
            "marks": int(section_marks) if float(section_marks).is_integer() else section_marks,
            "questions": questions,
        })
    for index, question in enumerate(accepted, start=1):
        question["id"] = f"q{index}"
    total_marks = round(sum(marks), 2)
    if float(total_marks).is_integer():
        total_marks = int(total_marks)
    duration = int(shape["duration_minutes"])
    file_names = ", ".join(str(file.get("name")) for file in ctx.files)
    title = title or f"{shape['label_en']} Exam — {ctx.files[0].get('name')}"
    counts = {k: sum(1 for q in accepted if _mix_key(q["type"]) == k) for k in quota}
    profile = DIFFICULTY_PROFILES[difficulty]
    note = "" if len(accepted) >= total else (
        f" (المادة مكفتش {total} سؤال كاملين)" if arabic
        else f" (the material supported {len(accepted)} of {total} questions)")
    content = (
        f"امتحان **{shape['label_ar']}** بمستوى **{profile['label_ar']}** جاهز من **{file_names}**: "
        f"{len(accepted)} سؤال ({counts['multiple_choice']} اختيار من متعدد، "
        f"{counts['true_false']} صح/غلط، {counts['article']} مقالي) من **{total_marks} درجة**، "
        f"الوقت المقترح {duration} دقيقة{note}."
        if arabic else
        f"Your **{profile['label_en'].lower()} {shape['label_en'].lower()} exam** on "
        f"**{file_names}** is ready: {len(accepted)} questions "
        f"({counts['multiple_choice']} MCQ, {counts['true_false']} true/false, "
        f"{counts['article']} article) out of **{total_marks} marks**, "
        f"suggested time {duration} minutes{note}."
    )
    metadata = {
        "title": title,
        "exam_kind": kind,
        "difficulty": difficulty,
        "duration_minutes": duration,
        "total_marks": total_marks,
        "marks_cap": int(cap),
        "question_count": len(accepted),
        "target_questions": total,
        "type_counts": counts,
        "instructions": instructions or (
            "جاوب على كل الأسئلة. وضّح خطوات الحل عند الحاجة." if arabic
            else "Answer all questions. Show your work where needed."),
        "sections": sections,
        "file_ids": [str(file["id"]) for file in ctx.files],
        "file_names": [str(file.get("name")) for file in ctx.files],
    }
    return AgentOutput(
        agent=AGENT_ID,
        content=content,
        citations=citations_for(ctx.retrieved),
        tool_label="Prepared an exam paper",
        artifact_type="exam",
        artifact_title=title,
        artifact_metadata=metadata,
    )
