"""Course-search agent: verified external course recommendations."""

from __future__ import annotations

import json

from .. import retrieval
from ..prompts import render_prompt
from . import web_search
from .base import (
    AgentContext,
    AgentOutput,
    AgentUnavailable,
    call_model,
    unavailable_output,
)

AGENT_ID = "course_search"


def _fallback_listing(results: list[dict[str, str]]) -> str:
    lines = ["Here are verified web results related to your request:", ""]
    for item in results:
        snippet = f" — {item['snippet'][:220]}" if item.get("snippet") else ""
        lines.append(f"- [{item['title']}]({item['url']}){snippet}")
    lines.extend(["", "Prices and availability can change; confirm details on each provider's page."])
    return "\n".join(lines)


def run(ctx: AgentContext) -> AgentOutput:
    topic_bits = [ctx.message]
    if ctx.files:
        topic_bits.append(" ".join(str(file.get("name")) for file in ctx.files))
    if ctx.retrieved:
        sections = [item.section for item in ctx.retrieved if item.section]
        if sections:
            topic_bits.extend(sections[:3])
        topic_bits.append(ctx.retrieved[0].content[:400])
    query = " ".join(" ".join(topic_bits).split())[:400]

    try:
        results = web_search.search_web(query, limit=5)
    except web_search.WebSearchError as exc:
        return AgentOutput(
            agent=AGENT_ID,
            content=str(exc),
            tool_label="Web search unavailable",
            tool_status="error",
            error=str(exc),
        )

    if not results:
        return AgentOutput(
            agent=AGENT_ID,
            content="The web search returned no verified results for this topic. Try naming the subject more specifically.",
            tool_label="Searched the web",
            tool_status="done",
            error="No verified web results were returned.",
        )

    results_text = json.dumps(results, ensure_ascii=False, indent=2)
    prompt = render_prompt("course_search", message=ctx.message, results=results_text)
    try:
        content = call_model(ctx, prompt)
    except AgentUnavailable:
        content = _fallback_listing(results)

    return AgentOutput(
        agent=AGENT_ID,
        content=content,
        citations=retrieval.citations(ctx.retrieved),
        tool_label="Searched the web for courses",
        artifact_type="course_recommendations",
        artifact_title=f"Course recommendations — {query[:60]}",
        artifact_metadata={
            "query": query,
            "provider": web_search.configured_provider(),
            "results": results,
            "file_ids": [str(file["id"]) for file in ctx.files],
        },
    )
