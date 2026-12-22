"""Quiz agent: structured, interactive practice quizzes."""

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
from .routing import parse_count

AGENT_ID = "quiz"
_ALLOWED_TYPES = {"multiple_choice", "true_false", "short_answer", "fill_blank"}


def _normalize_question(raw: Any, index: int) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    prompt = str(raw.get("prompt") or raw.get("question") or "").strip()
    if not prompt:
        return None
    question_type = str(raw.get("type") or "multiple_choice").strip().lower()
    if question_type not in _ALLOWED_TYPES:
        question_type = "multiple_choice"
    raw_options = raw.get("options")
    options = [str(option).strip() for option in raw_options if str(option).strip()] if isinstance(raw_options, list) else []
    answer_index: Any = raw.get("answer_index")
    if question_type == "true_false" and len(options) != 2:
        options = ["True", "False"]
    if question_type in {"multiple_choice", "true_false"}:
        if not isinstance(answer_index, int) or not (0 <= answer_index < len(options)):
            answer = str(raw.get("answer") or "").strip()
            if answer and answer in options:
                answer_index = options.index(answer)
            else:
                return None
    else:
        options = []
        if not isinstance(answer_index, (str, int)) or not str(answer_index).strip():
            answer_index = str(raw.get("answer") or "").strip()
        if not str(answer_index).strip():
            return None
    return {
        "id": str(raw.get("id") or f"q{index}"),
        "type": question_type,
        "prompt": prompt,
        "options": options,
        "answer_index": answer_index,
        "explanation": str(raw.get("explanation") or "").strip(),
        "topic": str(raw.get("topic") or "").strip(),
        "difficulty": str(raw.get("difficulty") or "medium").strip().lower(),
    }


def run(ctx: AgentContext) -> AgentOutput:
    refusal = ensure_grounded_or_refuse(ctx, AGENT_ID, "Searched your files for quiz topics")
    if refusal is not None:
        return refusal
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

    count = parse_count(ctx.message, default=4)
    file_names = ", ".join(str(file.get("name")) for file in ctx.files)
    prompt = render_prompt(
        "quiz",
        message=f"{ctx.message}\nRequested question count: {count}",
        file_names=file_names,
        context=excerpt_context(ctx, max_chars=10000),
    )
    try:
        raw_text = call_model(ctx, prompt)
    except AgentUnavailable as exc:
        return unavailable_output(AGENT_ID, str(exc), "Quiz generation failed")

    data = parse_json_object(raw_text)
    if not data or not isinstance(data.get("questions"), list):
        return AgentOutput(
            agent=AGENT_ID,
            content=raw_text,
            citations=citations_for(ctx.retrieved),
            tool_label="Prepared a quiz",
        )

    questions = [
        normalized
        for index, raw in enumerate(data["questions"][:8], start=1)
        if (normalized := _normalize_question(raw, index)) is not None
    ]
    if not questions:
        return AgentOutput(
            agent=AGENT_ID,
            content="I could not build valid quiz questions from the selected material. Try a more specific topic or another file.",
            tool_label="Quiz generation failed",
            tool_status="error",
            error="The model response did not contain valid quiz questions.",
        )

    title = str(data.get("title") or f"Quiz — {ctx.files[0].get('name')}").strip()
    return AgentOutput(
        agent=AGENT_ID,
        content=(
            f"Here is a practice quiz on **{file_names}** with {len(questions)} "
            f"question{'s' if len(questions) != 1 else ''}. Answer them one at a time — "
            "the explanation appears after you choose."
        ),
        citations=citations_for(ctx.retrieved),
        tool_label="Prepared a quiz",
        artifact_type="quiz",
        artifact_title=title,
        artifact_metadata={
            "title": title,
            "questions": questions,
            "file_ids": [str(file["id"]) for file in ctx.files],
            "file_names": [str(file.get("name")) for file in ctx.files],
        },
    )
