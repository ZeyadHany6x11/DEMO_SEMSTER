"""Exam agent: structured exam generation with rubrics."""

from __future__ import annotations

from typing import Any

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


def _normalize_question(raw: Any, section_index: int, index: int) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    prompt = str(raw.get("prompt") or raw.get("question") or "").strip()
    if not prompt:
        return None
    question_type = str(raw.get("type") or "short_answer").strip().lower()
    if question_type not in _ALLOWED_TYPES:
        question_type = "short_answer"
    raw_options = raw.get("options")
    options = [str(option).strip() for option in raw_options if str(option).strip()] if isinstance(raw_options, list) else []
    if question_type == "true_false" and len(options) != 2:
        options = ["True", "False"]
    if question_type not in {"multiple_choice", "true_false"}:
        options = []
    answer_index: Any = raw.get("answer_index")
    if question_type in {"multiple_choice", "true_false"}:
        if not isinstance(answer_index, int) or not (0 <= answer_index < len(options)):
            answer_index = None
    try:
        marks = int(raw.get("marks") or 0)
    except (TypeError, ValueError):
        marks = 0
    if marks <= 0:
        marks = 5 if question_type in {"multiple_choice", "true_false"} else 10
    return {
        "id": str(raw.get("id") or f"s{section_index}q{index}"),
        "type": question_type,
        "prompt": prompt,
        "options": options,
        "answer_index": answer_index,
        "answer": str(raw.get("answer") or "").strip(),
        "marks": marks,
        "rubric": str(raw.get("rubric") or "").strip(),
    }


def _normalize_sections(raw_sections: Any) -> list[dict[str, Any]]:
    sections: list[dict[str, Any]] = []
    if not isinstance(raw_sections, list):
        return sections
    for section_index, raw_section in enumerate(raw_sections[:6], start=1):
        if not isinstance(raw_section, dict):
            continue
        raw_questions = raw_section.get("questions")
        if not isinstance(raw_questions, list):
            continue
        questions = [
            normalized
            for index, raw_question in enumerate(raw_questions[:12], start=1)
            if (normalized := _normalize_question(raw_question, section_index, index)) is not None
        ]
        if not questions:
            continue
        computed_marks = sum(question["marks"] for question in questions)
        try:
            marks = int(raw_section.get("marks") or 0)
        except (TypeError, ValueError):
            marks = 0
        sections.append(
            {
                "title": str(raw_section.get("title") or f"Section {section_index}").strip(),
                "marks": marks if marks > 0 else computed_marks,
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
        duration = max(20, total_marks)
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
