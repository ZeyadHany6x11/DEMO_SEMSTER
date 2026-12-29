"""Summarizer agent: full-document hierarchical (map-reduce) summaries."""

from __future__ import annotations

from typing import Any

from .. import retrieval
from ..prompts import render_prompt
from .base import (
    AgentContext,
    AgentOutput,
    AgentUnavailable,
    call_model,
    citations_for,
    format_history,
    unavailable_output,
)

AGENT_ID = "summarizer"
MAP_BATCH_CHARS = 12000
REDUCE_BATCH_CHARS = 14000
FINAL_REDUCE_CHARS = 16000
MAX_REDUCE_LEVELS = 6


def _file_label(files: list[dict]) -> str:
    names = [str(file.get("name", "File")) for file in files]
    if not names:
        return "Summary"
    if len(names) == 1:
        return f"Summary - {names[0]}"
    return f"Summary - {len(names)} files"


def _location(item: retrieval.RetrievedChunk) -> str:
    if item.page:
        return f"p. {item.page}"
    if item.slide:
        return f"slide {item.slide}"
    if item.sheet_name:
        return f"sheet {item.sheet_name}"
    return "document"


def _chunk_block(item: retrieval.RetrievedChunk, index: int) -> str:
    section = f" - section: {item.section}" if item.section else ""
    return f"### [{index}] {item.file_name} ({_location(item)}{section})\n{item.content}"


def _batch_chunks(
    chunks: list[retrieval.RetrievedChunk], max_chars: int
) -> list[list[retrieval.RetrievedChunk]]:
    batches: list[list[retrieval.RetrievedChunk]] = []
    current: list[retrieval.RetrievedChunk] = []
    total = 0
    for chunk in chunks:
        size = len(chunk.content) + 120
        if current and total + size > max_chars:
            batches.append(current)
            current = []
            total = 0
        current.append(chunk)
        total += size
    if current:
        batches.append(current)
    return batches


def _render_chunks(chunks: list[retrieval.RetrievedChunk]) -> str:
    blocks: list[str] = []
    total = 0
    for index, chunk in enumerate(chunks, start=1):
        block = _chunk_block(chunk, index)
        # A single very large chunk is still sent whole; every chunk is covered.
        blocks.append(block)
        total += len(block)
    return "\n\n".join(blocks)


def _batch_texts(
    label: str, texts: list[str], max_chars: int
) -> list[list[tuple[int, str]]]:
    """Group numbered notes without dropping any note."""

    batches: list[list[tuple[int, str]]] = []
    current: list[tuple[int, str]] = []
    total = 0
    for index, text in enumerate(texts, start=1):
        size = len(text) + len(label) + 80
        if current and total + size > max_chars:
            batches.append(current)
            current = []
            total = 0
        current.append((index, text))
        total += size
    if current:
        batches.append(current)
    return batches


def _map_batch(
    ctx: AgentContext,
    file_name: str,
    outline_text: str,
    batch: list[retrieval.RetrievedChunk],
    batch_index: int,
    batch_count: int,
) -> tuple[str, int]:
    prompt = render_prompt(
        "summarizer_map",
        message=ctx.message,
        file_name=file_name,
        batch_index=str(batch_index),
        batch_count=str(batch_count),
        outline=outline_text,
        context=_render_chunks(batch),
    )
    notes = call_model(ctx, prompt)
    return notes, sum(len(item.content) for item in batch)


def _reduce_notes(
    ctx: AgentContext,
    file_name: str,
    outline_text: str,
    notes: list[str],
    *,
    history_text: str,
    level: int = 0,
    stats: dict[str, Any] | None = None,
) -> tuple[str, int]:
    """Recursively combine notes until one model call can produce the summary."""

    combined = "\n\n".join(
        f"### Batch notes {index}\n{text}" for index, text in enumerate(notes, start=1)
    )
    if len(combined) <= FINAL_REDUCE_CHARS:
        prompt = render_prompt(
            "summarizer",
            message=ctx.message,
            file_name=file_name,
            outline=outline_text,
            history=history_text,
            context=combined,
        )
        return call_model(ctx, prompt), 1

    reduced: list[str] = []
    calls = 0
    batches = _batch_texts("Notes batch", notes, REDUCE_BATCH_CHARS)
    if level >= MAX_REDUCE_LEVELS or len(batches) >= len(notes):
        # Safety valve for pathological input: keep one final call within
        # budget, but never silently drop the tail of the notes.
        dropped = len(combined) - FINAL_REDUCE_CHARS
        if stats is not None:
            stats["truncated"] = True
            stats["truncated_chars"] = int(stats.get("truncated_chars") or 0) + dropped
        prompt = render_prompt(
            "summarizer",
            message=ctx.message,
            file_name=file_name,
            outline=outline_text,
            history=history_text,
            context=combined[:FINAL_REDUCE_CHARS],
        )
        summary = call_model(ctx, prompt)
        return (
            summary
            + "\n\n> Note: this document was very long, so part of the "
            "intermediate notes could not be included in the final summary.",
            1,
        )
    for batch_index, batch in enumerate(batches, start=1):
        batch_notes = "\n\n".join(f"### Note {index}\n{text}" for index, text in batch)
        prompt = render_prompt(
            "summarizer_reduce",
            message=ctx.message,
            file_name=file_name,
            batch_index=str(batch_index),
            batch_count=str(len(batches)),
            outline=outline_text,
            notes=batch_notes,
        )
        reduced.append(call_model(ctx, prompt))
        calls += 1
    final, more_calls = _reduce_notes(
        ctx,
        file_name,
        outline_text,
        reduced,
        history_text=history_text,
        level=level + 1,
        stats=stats,
    )
    return final, calls + more_calls


def _summarize_file(
    ctx: AgentContext,
    file: dict[str, Any],
    outline_text: str,
    history_text: str,
) -> tuple[str, list[retrieval.RetrievedChunk], dict[str, Any]]:
    file_id = str(file["id"])
    file_name = str(file.get("name") or "File")
    chunks = retrieval.document_chunks(ctx.owner_id, file_id)
    if not chunks:
        return f"## {file_name}\nNo extractable text was found in this file.", [], {}

    total_chars = sum(len(item.content) for item in chunks)
    if total_chars <= MAP_BATCH_CHARS:
        material = _render_chunks(chunks)
        prompt = render_prompt(
            "summarizer",
            message=ctx.message,
            file_name=file_name,
            outline=outline_text,
            history=history_text,
            context=material,
        )
        summary = call_model(ctx, prompt)
        return (
            summary,
            chunks,
            {
                "mode": "single-pass",
                "chunks": len(chunks),
                "batches": 1,
                "chars": total_chars,
                "model_calls": 1,
            },
        )

    batches = _batch_chunks(chunks, MAP_BATCH_CHARS)
    map_notes: list[str] = []
    model_calls = 0
    covered_chars = 0
    for index, batch in enumerate(batches, start=1):
        notes, covered = _map_batch(ctx, file_name, outline_text, batch, index, len(batches))
        map_notes.append(notes)
        covered_chars += covered
        model_calls += 1
    reduce_stats: dict[str, Any] = {}
    summary, reduce_calls = _reduce_notes(
        ctx,
        file_name,
        outline_text,
        map_notes,
        history_text=history_text,
        stats=reduce_stats,
    )
    model_calls += reduce_calls
    return (
        summary,
        chunks,
        {
            "mode": "map-reduce",
            "chunks": len(chunks),
            "batches": len(batches),
            "chars": covered_chars,
            "model_calls": model_calls,
        },
    )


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
    summarized: list[dict[str, Any]] = []
    stats: list[dict[str, Any]] = []
    history_text = format_history(ctx.history)

    for file in ctx.files:
        file_name = str(file.get("name"))
        if file.get("status") not in {"READY", "PARTIALLY_PROCESSED"}:
            sections.append(
                f"## {file_name}\nThis file is still **{file.get('status')}**, so I cannot summarize it yet."
            )
            continue
        outline = retrieval.document_outline(ctx.owner_id, str(file["id"]))
        outline_text = "\n".join(f"- {item}" for item in outline) or "(no headings detected)"
        try:
            summary, refs, file_stats = _summarize_file(ctx, file, outline_text, history_text)
        except AgentUnavailable as exc:
            return unavailable_output(AGENT_ID, str(exc), "Summary failed")
        summarized.append(file)
        references.extend(refs)
        if file_stats:
            stats.append({"file": file_name, **file_stats})
        if len(ctx.files) > 1:
            sections.append(f"# {file_name}\n\n{summary}")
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

    title = _file_label(summarized)
    return AgentOutput(
        agent=AGENT_ID,
        content="\n\n---\n\n".join(sections),
        citations=citations_for(references),
        tool_label="Prepared a full-document summary",
        artifact_type="summary",
        artifact_title=title,
        artifact_metadata={
            "file_ids": [str(file["id"]) for file in ctx.files],
            "file_names": [str(file.get("name")) for file in summarized],
            "scope": "whole-document",
            "summary_mode": "map-reduce" if any(item.get("mode") == "map-reduce" for item in stats) else "single-pass",
            "summary_stats": stats,
            "truncated": any(item.get("truncated") for item in stats),
        },
    )
