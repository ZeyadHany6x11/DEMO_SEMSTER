"""LangGraph orchestration for the Study Agent.

The graph routes a request to exactly one capability module under ``agents/``.
Shared retrieval, model access, prompts, and persistence stay outside the graph.
If LangGraph is unavailable in the current environment, the same routing runs
sequentially with identical results.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from . import retrieval
from .agents import course_search, exam, quiz, summarizer, tutor, video
from .agents.base import AgentContext, AgentOutput
from .agents.routing import AGENT_IDS, classify_intent, needs_file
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


def resolve_intent(message: str, *, has_files: bool, agent_hint: str | None = None) -> str:
    if agent_hint in AGENT_RUNNERS:
        return str(agent_hint)
    return classify_intent(message, has_files=has_files)


def _run_graph(ctx: AgentContext, intent: str) -> AgentOutput:
    graph = _compiled_graph()
    result = graph.invoke({"ctx": ctx, "intent": intent})
    output = result.get("output")
    if not isinstance(output, AgentOutput):
        raise RuntimeError("The Study Agent graph returned no output.")
    return output


def _run_sequential(ctx: AgentContext, intent: str) -> AgentOutput:
    runner = AGENT_RUNNERS.get(intent, tutor.run)
    return runner(ctx)


@lru_cache(maxsize=1)
def _compiled_graph() -> Any:
    from typing import TypedDict

    from langgraph.graph import END, START, StateGraph

    class StudyState(TypedDict, total=False):
        ctx: AgentContext
        intent: str
        output: AgentOutput

    def route_node(state: StudyState) -> dict[str, Any]:
        return {"intent": state.get("intent", "tutor")}

    def make_agent_node(agent_id: str) -> Any:
        def node(state: StudyState) -> dict[str, Any]:
            return {"output": AGENT_RUNNERS[agent_id](state["ctx"])}

        return node

    builder = StateGraph(StudyState)
    builder.add_node("route", route_node)
    builder.add_edge(START, "route")
    for agent_id in AGENT_IDS:
        builder.add_node(agent_id, make_agent_node(agent_id))
    builder.add_conditional_edges(
        "route",
        lambda state: state.get("intent", "tutor"),
        {agent_id: agent_id for agent_id in AGENT_IDS},
    )
    for agent_id in AGENT_IDS:
        builder.add_edge(agent_id, END)
    return builder.compile()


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

    intent = resolve_intent(message, has_files=bool(resolved_files), agent_hint=agent_hint)
    if needs_file(intent) and not resolved_files:
        return AgentOutput(
            agent=intent,
            content=_FILE_REQUIRED_MESSAGES.get(intent, "Select a file first."),
            tool_label="Waiting for a file",
            tool_status="error",
        )

    retrieved = retrieval.search(owner_id, message, resolved_ids, top_k=8) if resolved_ids else []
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
        return _run_graph(ctx, intent)
    except Exception:
        # LangGraph is bundled in rag_vendor; if it cannot load we still route
        # deterministically through the same agent modules.
        try:
            return _run_sequential(ctx, intent)
        except Exception as exc:  # pragma: no cover - defensive boundary
            return AgentOutput(
                agent=intent,
                content=f"The Study Agent could not complete this request: {type(exc).__name__}.",
                tool_label="Request failed",
                tool_status="error",
                error=str(exc),
            )
