"""Tutor agent: grounded explanations and step-by-step teaching."""

from __future__ import annotations

import re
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
    format_files,
    format_history,
    parse_json_object,
    unavailable_output,
)

AGENT_ID = "tutor"
MAX_STEPS = 8


def _clean_text(value: Any, limit: int = 2000) -> str:
    return " ".join(str(value or "").split())[:limit]


def _clean_body(value: Any, limit: int = 1600) -> str:
    """Step body with line breaks/code indentation preserved.

    Collapsing whitespace (as _clean_text does) destroys code blocks,
    lists, and multi-line equations inside a step.
    """

    text = str(value or "").replace("\r\n", "\n").replace("\r", "\n")
    lines = [line.rstrip() for line in text.split("\n")]
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip("\n")
    return text.strip()[:limit].rstrip()


def _normalize_steps(raw_steps: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_steps, list):
        return []
    steps: list[dict[str, Any]] = []
    for raw in raw_steps:
        if len(steps) >= MAX_STEPS:
            break
        if not isinstance(raw, dict):
            continue
        title = _clean_text(raw.get("title"), 160)
        body = _clean_body(raw.get("body"))
        if not title or not body:
            continue
        steps.append({"index": len(steps) + 1, "title": title, "body": body})
    return steps


def _normalize_equation(raw: Any) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    latex = _clean_text(raw.get("latex"), 240)
    if not latex:
        return None
    numerator = _clean_text(raw.get("numerator"), 80) or None
    denominator = _clean_text(raw.get("denominator"), 80) or None
    # Only keep a stacked fraction when the marker really appears in the formula.
    if numerator and denominator and f"{numerator}/{denominator}" not in latex:
        numerator = None
        denominator = None
    if not numerator or not denominator:
        numerator = None
        denominator = None
    return {
        "latex": latex,
        "numerator": numerator,
        "denominator": denominator,
        "caption": _clean_text(raw.get("caption"), 300) or None,
    }


def structure_tutor_output(raw_text: str) -> dict[str, Any] | None:
    """Parse the model's structured explanation, or None when it replied in plain Markdown."""

    data = parse_json_object(raw_text)
    if not data:
        return None
    content = str(data.get("content") or "").strip()
    if not content:
        return None
    return {
        "content": content,
        "steps": _normalize_steps(data.get("steps")),
        "equation": _normalize_equation(data.get("equation")),
        "takeaway": _clean_text(data.get("takeaway"), 600) or None,
    }


def run(ctx: AgentContext) -> AgentOutput:
    refusal = ensure_grounded_or_refuse(ctx, AGENT_ID, "Searched your files")
    if refusal is not None:
        return refusal

    user_prompt = render_prompt(
        "tutor",
        message=ctx.message,
        files=format_files(ctx.files),
        context=excerpt_context(ctx),
        history=format_history(ctx.history),
    )
    try:
        text = call_model(ctx, user_prompt)
    except AgentUnavailable as exc:
        return unavailable_output(AGENT_ID, str(exc), "Explanation failed")

    label = "Explained from your materials" if ctx.retrieved else "General explanation (no file grounded)"
    structured = structure_tutor_output(text)
    if structured is None:
        # The model answered in plain Markdown instead of JSON: keep the answer as-is.
        return AgentOutput(
            agent=AGENT_ID,
            content=text.strip(),
            citations=citations_for(ctx.retrieved),
            tool_label=label,
        )
    return AgentOutput(
        agent=AGENT_ID,
        content=structured["content"],
        citations=citations_for(ctx.retrieved),
        steps=structured["steps"],
        equation=structured["equation"],
        takeaway=structured["takeaway"],
        tool_label=label,
    )
