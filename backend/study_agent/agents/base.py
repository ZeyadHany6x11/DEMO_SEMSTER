"""Shared contract and helpers used by every Study Agent capability."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

from .. import retrieval
from ..config import redact
from ..llm import StudyModelUnavailable, invoke_text
from ..prompts import load_prompt


class AgentUnavailable(RuntimeError):
    """Raised when the configured model cannot serve a request."""


@dataclass
class AgentContext:
    owner_id: str
    message: str
    history: list[dict[str, str]]
    file_ids: list[str]
    files: list[dict[str, Any]]
    retrieved: list[retrieval.RetrievedChunk] = field(default_factory=list)
    llm: Any | None = None
    conversation_id: str | None = None


@dataclass
class AgentOutput:
    agent: str
    content: str
    citations: list[dict[str, Any]] = field(default_factory=list)
    steps: list[dict[str, Any]] = field(default_factory=list)
    equation: dict[str, Any] | None = None
    takeaway: str | None = None
    tool_label: str = ""
    tool_status: str = "done"
    artifact_type: str | None = None
    artifact_title: str | None = None
    artifact_status: str = "READY"
    artifact_metadata: dict[str, Any] = field(default_factory=dict)
    error: str | None = None

    def meta(self) -> dict[str, Any]:
        return {
            "citations": self.citations,
            "tool": {"id": self.agent, "label": self.tool_label or self.agent, "status": self.tool_status},
            "steps": self.steps,
            "equation": self.equation,
            "takeaway": self.takeaway,
        }


def system_prompt() -> str:
    return load_prompt("system")


def format_files(files: list[dict[str, Any]]) -> str:
    if not files:
        return "(No files selected.)"
    lines = []
    for file in files:
        page_info = f", {file.get('page_count')} pages" if file.get("page_count") else ""
        lines.append(f"- {file.get('name')} ({file.get('type', 'file')}{page_info}, status {file.get('status')})")
    return "\n".join(lines)


def format_history(history: list[dict[str, str]], limit: int = 8) -> str:
    if not history:
        return "(No earlier messages.)"
    lines: list[str] = []
    for item in history[-limit:]:
        role = "Student" if item.get("role") == "user" else "Study Agent"
        text = " ".join(str(item.get("content", "")).split())
        lines.append(f"{role}: {text[:600]}")
    return "\n".join(lines)


def context_block(retrieved: list[retrieval.RetrievedChunk]) -> str:
    return retrieval.format_context(retrieved)


def citations_for(retrieved: list[retrieval.RetrievedChunk]) -> list[dict[str, Any]]:
    return retrieval.citations(retrieved)


def call_model(ctx: AgentContext, user_prompt: str) -> str:
    try:
        return invoke_text(ctx.llm, system_prompt(), user_prompt)
    except StudyModelUnavailable as exc:
        raise AgentUnavailable(str(exc)) from exc
    except Exception as exc:  # provider errors are summarized, never logged with secrets
        raise AgentUnavailable(f"The model provider could not complete the request: {redact(str(exc))}") from exc


def unavailable_output(agent: str, message: str, label: str) -> AgentOutput:
    return AgentOutput(
        agent=agent,
        content=message,
        tool_label=label,
        tool_status="error",
        error=message,
    )


def parse_json_object(text: str) -> dict[str, Any] | None:
    """Extract the first JSON object from a model response."""

    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```(?:json)?\s*", "", stripped)
        stripped = re.sub(r"\s*```$", "", stripped)
    decoder = json.JSONDecoder()
    for index, char in enumerate(stripped):
        if char != "{":
            continue
        try:
            value, _ = decoder.raw_decode(stripped[index:])
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            return value
    return None


def excerpt_context(ctx: AgentContext, max_chars: int = 9000) -> str:
    if not ctx.retrieved:
        return "(No matching excerpts were retrieved from the selected files.)"
    blocks: list[str] = []
    total = 0
    for index, item in enumerate(ctx.retrieved, start=1):
        location = (
            f"p. {item.page}" if item.page else
            f"slide {item.slide}" if item.slide else
            f"sheet {item.sheet_name}" if item.sheet_name else "document"
        )
        block = f"[{index}] {item.file_name} ({location}){': ' + item.section if item.section else ''}\n{item.content}"
        if total + len(block) > max_chars and blocks:
            break
        blocks.append(block)
        total += len(block)
    return "\n\n---\n\n".join(blocks)


def ensure_grounded_or_refuse(ctx: AgentContext, agent: str, label: str) -> AgentOutput | None:
    """Return a refusal output when files are selected but nothing was retrieved."""

    if ctx.file_ids and not ctx.retrieved:
        names = ", ".join(file.get("name", "your file") for file in ctx.files) or "the selected files"
        return AgentOutput(
            agent=agent,
            content=(
                f"I couldn't find text in **{names}** that supports an answer to this request. "
                "The file may still be processing, or it may not contain enough relevant detail. "
                "Try choosing a different file, asking about a specific section, or rephrasing the question."
            ),
            tool_label=label,
            tool_status="error",
            error="No relevant content was retrieved from the selected files.",
        )
    return None
