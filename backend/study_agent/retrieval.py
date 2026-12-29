"""Owner-scoped retrieval over indexed chunks with deterministic citations."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Any

from . import embeddings, store


@dataclass
class RetrievedChunk:
    chunk_id: str
    file_id: str
    file_name: str
    content: str
    page: int | None
    slide: int | None
    sheet_name: str | None
    section: str | None
    score: float


_TOKEN = re.compile(r"[\w\u0600-\u06ff]+", re.UNICODE)


def _tokens(text: str) -> list[str]:
    return [token.lower() for token in _TOKEN.findall(text) if len(token) > 1]


def _cosine(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if not norm_a or not norm_b:
        return 0.0
    return dot / (norm_a * norm_b)


def _keyword_score(query_tokens: list[str], content: str) -> float:
    if not query_tokens:
        return 0.0
    content_lower = content.lower()
    content_tokens = _tokens(content_lower)
    if not content_tokens:
        return 0.0
    token_set = set(content_tokens)
    matched = sum(1 for token in set(query_tokens) if token in token_set or token in content_lower)
    coverage = matched / len(set(query_tokens))
    phrase_bonus = 0.25 if " ".join(query_tokens) in content_lower else 0.0
    return coverage + phrase_bonus


def search(
    owner_id: str,
    query: str,
    file_ids: list[str] | None = None,
    top_k: int = 6,
) -> list[RetrievedChunk]:
    rows = store.list_chunks(owner_id, file_ids)
    if not rows:
        return []
    query_tokens = _tokens(query)
    query_vector = embeddings.embed_query(query) if embeddings.embeddings_available() else None
    scored: list[RetrievedChunk] = []
    for row in rows:
        embedding = row.get("embedding")
        semantic = _cosine(query_vector, embedding) if query_vector and embedding else 0.0
        lexical = _keyword_score(query_tokens, row["content"])
        score = (semantic * 0.7 + lexical * 0.3) if query_vector else lexical
        if score <= 0:
            continue
        scored.append(
            RetrievedChunk(
                chunk_id=row["id"],
                file_id=row["file_id"],
                file_name=row["file_name"],
                content=row["content"],
                page=row["page_number"],
                slide=row["slide_number"],
                sheet_name=row["sheet_name"],
                section=(row["metadata"] or {}).get("section"),
                score=score,
            )
        )
    scored.sort(key=lambda item: item.score, reverse=True)
    # Deduplicate near-identical citations (same file/page/section).
    seen: set[tuple[str, int | None, int | None, str | None]] = set()
    results: list[RetrievedChunk] = []
    for item in scored:
        key = (item.file_id, item.page, item.slide, item.section)
        if key in seen:
            continue
        seen.add(key)
        results.append(item)
        if len(results) >= top_k:
            break
    return results


def format_context(retrieved: list[RetrievedChunk], limit: int = 5) -> str:
    if not retrieved:
        return "(No matching text was retrieved from the selected files.)"
    blocks: list[str] = []
    for index, item in enumerate(retrieved[:limit], start=1):
        location = (
            f"page {item.page}" if item.page else
            f"slide {item.slide}" if item.slide else
            f"sheet {item.sheet_name}" if item.sheet_name else
            "document"
        )
        section = f" · section: {item.section}" if item.section else ""
        blocks.append(
            f"[{index}] {item.file_name} ({location}{section})\n{item.content[:2400]}"
        )
    return "\n\n---\n\n".join(blocks)


def citations(retrieved: list[RetrievedChunk]) -> list[dict[str, Any]]:
    output: list[dict[str, Any]] = []
    seen: set[tuple[str, int | None, int | None, str | None]] = set()
    for item in retrieved:
        key = (item.file_id, item.page, item.slide, item.section)
        if key in seen:
            continue
        seen.add(key)
        output.append(
            {
                "file_id": item.file_id,
                "file_name": item.file_name,
                "page": item.page,
                "slide": item.slide,
                "section": item.section,
                "snippet": " ".join(item.content.split())[:180],
            }
        )
    return output


def document_chunks(owner_id: str, file_id: str) -> list[RetrievedChunk]:
    """Every indexed chunk for one owned file, in document order."""

    rows = store.list_chunks(owner_id, [file_id])
    return [
        RetrievedChunk(
            chunk_id=row["id"],
            file_id=row["file_id"],
            file_name=row["file_name"],
            content=row["content"],
            page=row["page_number"],
            slide=row["slide_number"],
            sheet_name=row["sheet_name"],
            section=(row["metadata"] or {}).get("section"),
            score=1.0,
        )
        for row in rows
    ]


def whole_document_context(owner_id: str, file_id: str, max_chars: int = 12000) -> tuple[str, list[RetrievedChunk]]:
    """Return ordered chunk text for hierarchical whole-document work."""

    pieces: list[str] = []
    refs: list[RetrievedChunk] = []
    total = 0
    for item in document_chunks(owner_id, file_id):
        location = (
            f"page {item.page}" if item.page else
            f"slide {item.slide}" if item.slide else
            f"sheet {item.sheet_name}" if item.sheet_name else "document"
        )
        chunk = f"### {item.file_name} - {location}\n{item.content}"
        if total + len(chunk) > max_chars and pieces:
            break
        pieces.append(chunk)
        total += len(chunk)
        refs.append(item)
    return "\n\n".join(pieces), refs


def document_outline(owner_id: str, file_id: str) -> list[str]:
    rows = store.list_chunks(owner_id, [file_id])
    outline: list[str] = []
    for row in rows:
        section = (row["metadata"] or {}).get("section")
        if section and section not in outline:
            outline.append(section)
    return outline[:20]
