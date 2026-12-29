"""Plain-Python orchestration for the Study Agent.

Routing is one deterministic dispatch to exactly one capability module
under ``agents/``. No graph framework: a single call means a failure can
never re-run an agent (duplicate model cost / side effects), and the whole
flow stays readable in one file.
"""

from __future__ import annotations

from typing import Any

from . import retrieval
from .agents import course_search, exam, quiz, summarizer, tutor, video
from .agents.base import AgentContext, AgentOutput
from .agents.routing import bare_choice_agent, classify_intent, needs_file
from .llm import try_get_study_llm
from . import store

AGENT_RUNNERS: dict[str, Any] = {
    "tutor": tutor.run,
    "summarizer": summarizer.run,
    "quiz": quiz.run,
    "exam": exam.run,
    "course_search": course_search.run,
    "video": video.run,
}

_FILE_REQUIRED_MESSAGES = {
    "summarizer": "Choose a file in **Study context** first, then ask me to summarize it.",
    "quiz": "Choose a file in **Study context** first, then ask me quiz you on it.",
    "exam": "Choose one or more files in **Study context** first, then ask me to create an exam.",
    "video": "Choose a file in **Study context** first, then ask for a video lesson.",
}


def resolve_intent(message: str, *, has_files: bool, agent_hint: str | None = None,
                   history: list[dict[str, str]] | None = None) -> str:
    if agent_hint in AGENT_RUNNERS:
        return str(agent_hint)
    # A bare typed reply to a difficulty/midterm-final choice prompt
    # ("hard", "صعب", "final") goes back to the agent that asked.
    pending = bare_choice_agent(message, history or [])
    if pending:
        return pending
    return classify_intent(message, has_files=has_files)


def _dispatch(ctx: AgentContext, intent: str) -> AgentOutput:
    """Run exactly one agent, exactly once."""

    runner = AGENT_RUNNERS.get(intent, tutor.run)
    return runner(ctx)


def run_study_agent(
    *,
    owner_id: str,
    message: str,
    history: list[dict[str, str]] | None = None,
    file_ids: list[str] | None = None,
    agent_hint: str | None = None,
) -> AgentOutput:
    """Resolve context, retrieve evidence, route to one agent, and return output."""

    resolved_files = []
    seen_ids: set[str] = set()
    for file_id in file_ids or []:
        if file_id in seen_ids:
            continue
        seen_ids.add(file_id)
        file = store.get_file(owner_id, file_id)
        if file is not None:
            resolved_files.append(file)
    resolved_ids = [str(file["id"]) for file in resolved_files]

    intent = resolve_intent(message, has_files=bool(resolved_files), agent_hint=agent_hint, history=history)
    if needs_file(intent) and not resolved_files:
        return AgentOutput(
            agent=intent,
            content=_FILE_REQUIRED_MESSAGES.get(intent, "Select a file first."),
            tool_label="Waiting for a file",
            tool_status="error",
        )

    if not resolved_ids:
        retrieved = []
    elif intent in {"quiz", "exam"}:
        # Whole-document coverage, not just the top-ranked topic cluster.
        # 24 chunks: batched quiz/exam generation slices these per round
        # so 20-50 questions cover the whole document, not one topic.
        retrieved = retrieval.coverage_search(owner_id, message, resolved_ids, top_k=24)
    else:
        retrieved = retrieval.search(owner_id, message, resolved_ids, top_k=8)
    ctx = AgentContext(
        owner_id=owner_id,
        message=message,
        history=history or [],
        file_ids=resolved_ids,
        files=resolved_files,
        retrieved=retrieved,
        llm=try_get_study_llm(),
    )

    try:
        return _dispatch(ctx, intent)
    except Exception as exc:  # defensive boundary: report, never re-run
        return AgentOutput(
            agent=intent,
            content=f"The Study Agent could not complete this request: {type(exc).__name__}.",
            tool_label="Request failed",
            tool_status="error",
            error=str(exc),
        )
