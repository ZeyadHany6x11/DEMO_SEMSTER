"""Exam agent: structured exam generation with rubrics."""

from __future__ import annotations

from typing import Any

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


def run(ctx: AgentContext) -> AgentOutput:
    refusal = ensure_grounded_or_refuse(ctx, AGENT_ID, "Searched your files for exam topics")
    if refusal is not None:
        return refusal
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

    file_names = ", ".join(str(file.get("name")) for file in ctx.files)
    prompt = render_prompt(
        "exam",
        message=ctx.message,
        file_names=file_names,
        context=excerpt_context(ctx, max_chars=10000),
    )
    try:
        raw_text = call_model(ctx, prompt)
    except AgentUnavailable as exc:
        return unavailable_output(AGENT_ID, str(exc), "Exam generation failed")

    data = parse_json_object(raw_text)
    if not data:
        return AgentOutput(
            agent=AGENT_ID,
            content="I could not build a structured exam from the selected material. Try naming a chapter or a question mix.",
            tool_label="Exam generation failed",
            tool_status="error",
            error="The model response was not valid JSON.",
        )

    sections = _normalize_sections(data.get("sections"))
    if not sections:
        return AgentOutput(
            agent=AGENT_ID,
            content="The exam response did not contain usable questions. Please retry.",
            tool_label="Exam generation failed",
            tool_status="error",
            error="No valid exam sections were produced.",
        )

    total_marks = sum(section["marks"] for section in sections)
    try:
        duration = int(data.get("duration_minutes") or 0)
    except (TypeError, ValueError):
        duration = 0
    if duration <= 0:
        duration = max(20, int(total_marks))
    title = str(data.get("title") or f"Exam — {ctx.files[0].get('name')}").strip()
    question_count = sum(len(section["questions"]) for section in sections)
    metadata = {
        "title": title,
        "duration_minutes": duration,
        "total_marks": total_marks,
        "instructions": str(data.get("instructions") or "Answer all questions. Show your work where needed.").strip(),
        "sections": sections,
        "file_ids": [str(file["id"]) for file in ctx.files],
        "file_names": [str(file.get("name")) for file in ctx.files],
    }
    return AgentOutput(
        agent=AGENT_ID,
        content=(
            f"I created **{title}** from {file_names}: {question_count} questions across "
            f"{len(sections)} section{'s' if len(sections) != 1 else ''}, "
            f"{total_marks} marks, suggested time {duration} minutes."
        ),
        citations=citations_for(ctx.retrieved),
        tool_label="Prepared an exam paper",
        artifact_type="exam",
        artifact_title=title,
        artifact_metadata=metadata,
    )
