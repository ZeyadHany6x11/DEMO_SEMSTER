"""Summarizer agent: document-aware hierarchical summaries."""

from __future__ import annotations

from .. import retrieval
from ..prompts import render_prompt
from .base import (
    AgentContext,
    AgentOutput,
    AgentUnavailable,
    call_model,
    citations_for,
    unavailable_output,
)

AGENT_ID = "summarizer"


def _file_label(files: list[dict]) -> str:
    names = [str(file.get("name", "File")) for file in files]
    if not names:
        return "Summary"
    if len(names) == 1:
        return f"Summary — {names[0]}"
    return f"Summary — {len(names)} files"


def run(ctx: AgentContext) -> AgentOutput:
    if not ctx.files:
        return AgentOutput(
            agent=AGENT_ID,
            content=(
                "Choose a file from **Study context** first, then ask me to summarize it. "
                "I can summarize one file, several files, or the chapters you name."
            ),
            tool_label="Waiting for a file",
            tool_status="error",
        )

    sections: list[str] = []
    references: list[retrieval.RetrievedChunk] = []
    summarized: list[str] = []
    for file in ctx.files:
        if file.get("status") not in {"READY", "PARTIALLY_PROCESSED"}:
            sections.append(f"## {file.get('name')}\nThis file is still **{file.get('status')}**, so I cannot summarize it yet.")
            continue
        material, refs = retrieval.whole_document_context(ctx.owner_id, str(file["id"]), max_chars=12000)
        if not material.strip():
            sections.append(f"## {file.get('name')}\nNo extractable text was found in this file.")
            continue
        outline = retrieval.document_outline(ctx.owner_id, str(file["id"]))
        outline_text = "\n".join(f"- {item}" for item in outline) or "(no headings detected)"
        prompt = render_prompt(
            "summarizer",
            message=ctx.message,
            file_name=str(file.get("name")),
            outline=outline_text,
            context=material,
        )
        try:
            summary = call_model(ctx, prompt)
        except AgentUnavailable as exc:
            return unavailable_output(AGENT_ID, str(exc), "Summary failed")
        summarized.append(str(file.get("name")))
        references.extend(refs)
        if len(ctx.files) > 1:
            sections.append(f"# {file.get('name')}\n\n{summary}")
        else:
            sections.append(summary)

    if not summarized:
        return AgentOutput(
            agent=AGENT_ID,
            content="\n\n".join(sections) or "I could not summarize the selected files yet.",
            tool_label="Summary not available",
            tool_status="error",
            error="No selected file was ready for summarization.",
        )

    title = _file_label([file for file in ctx.files if file.get("name") in summarized])
    return AgentOutput(
        agent=AGENT_ID,
        content="\n\n---\n\n".join(sections),
        citations=citations_for(references),
        tool_label="Prepared a document-aware summary",
        artifact_type="summary",
        artifact_title=title,
        artifact_metadata={
            "file_ids": [str(file["id"]) for file in ctx.files],
            "file_names": summarized,
            "scope": "whole-document",
        },
    )
