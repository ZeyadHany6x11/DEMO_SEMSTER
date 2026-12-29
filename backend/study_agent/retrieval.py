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


_STOPWORDS = {
    "the", "a", "an", "is", "are", "was", "were", "what", "why", "how",
    "when", "where", "which", "who", "explain", "describe", "tell", "about",
    "please", "this", "that", "with", "from", "into", "does", "did", "can",
    "في", "من", "إلى", "الى", "على", "ما", "ماذا", "كيف", "لماذا", "متى",
    "اشرح", "شرح", "عن", "هو", "هي", "أن", "ان", "لا", "لم", "لن",
}


def _query_tokens(query: str) -> list[str]:
    tokens = _tokens(query)
    meaningful = [token for token in tokens if token not in _STOPWORDS]
    return meaningful or tokens


def _cosine(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if not norm_a or not norm_b:
        return 0.0
    return dot / (norm_a * norm_b)


def _keyword_coverage(query_tokens: list[str], content: str) -> float:
    """Fraction of distinct query tokens present as whole tokens.

    Token-set matching only: substring matching made "art" match "part"
    and let unrelated chunks pass as grounded evidence.
    """

    wanted = set(query_tokens)
    if not wanted:
        return 0.0
    present = set(_tokens(content))
    return len(wanted & present) / len(wanted)


def _keyword_score(query_tokens: list[str], content: str) -> float:
    coverage = _keyword_coverage(query_tokens, content)
    if coverage == 0.0 or len(query_tokens) < 2:
        return coverage
    content_phrase = " ".join(_tokens(content))
    phrase = " ".join(query_tokens)
    return coverage + (0.25 if phrase in content_phrase else 0.0)


# BGE-M3 cosine: genuinely related study chunks usually score well above
# this; unrelated text clusters below it. Lexical coverage can still rescue
# exact-term matches (course codes, names) the embedding underrates.
SEMANTIC_FLOOR = 0.45
LEXICAL_FLOOR = 0.5


def _is_relevant(semantic: float, coverage: float, *, has_semantic: bool) -> bool:
    if has_semantic:
        return semantic >= SEMANTIC_FLOOR or coverage >= LEXICAL_FLOOR
    # Keyword-only: one strong token for short queries, a third of a longer
    # query, so a single generic word cannot ground an answer.
    return coverage >= LEXICAL_FLOOR

def search(
    owner_id: str,
    query: str,
    file_ids: list[str] | None = None,
    top_k: int = 6,
) -> list[RetrievedChunk]:
    rows = store.list_chunks(owner_id, file_ids)
    if not rows:
        return []
    query_tokens = _query_tokens(query)
    # embed_query loads the model on first real use; embeddings_available()
    # stays a cheap health check that never triggers a download.
    query_vector = embeddings.embed_query(query)
    scored: list[RetrievedChunk] = []
    for row in rows:
        embedding = row.get("embedding")
        has_semantic = bool(query_vector and embedding)
        semantic = _cosine(query_vector, embedding) if has_semantic else 0.0
        coverage = _keyword_coverage(query_tokens, row["content"])
        if not _is_relevant(semantic, coverage, has_semantic=has_semantic):
            continue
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


def coverage_search(
    owner_id: str,
    query: str,
    file_ids: list[str] | None = None,
    top_k: int = 8,
) -> list[RetrievedChunk]:
    """Relevant chunks spread across the whole selected document(s).

    Quiz/exam generation from only the top-ranked chunks over-samples one
    topic. Split the document (in order) into ``top_k`` contiguous
    segments and take the best-ranked chunk from each segment, falling
    back to the segment's middle chunk when nothing there ranked. When the
    request is a bare instruction ("create an exam") with no topical
    matches, this still returns whole-document coverage instead of
    refusing; when a topic is named, ranked chunks win their segment.
    """

    if top_k <= 0:
        return []
    all_chunks: list[RetrievedChunk] = []
    for file_id in file_ids or []:
        all_chunks.extend(document_chunks(owner_id, file_id))
    if not all_chunks:
        return []
    ranked = {item.chunk_id: item for item in search(owner_id, query, file_ids, top_k=40)}
    if len(all_chunks) <= top_k:
        return [ranked.get(item.chunk_id, item) for item in all_chunks]
    picks: list[RetrievedChunk] = []
    seen: set[str] = set()
    for segment in range(top_k):
        start = segment * len(all_chunks) // top_k
        end = (segment + 1) * len(all_chunks) // top_k
        window = all_chunks[start:end] or all_chunks[start : start + 1]
        best = max(
            window,
            key=lambda item: ranked[item.chunk_id].score if item.chunk_id in ranked else -1.0,
        )
        if best.chunk_id not in ranked:
            best = window[len(window) // 2]
        if best.chunk_id in seen:
            continue
        seen.add(best.chunk_id)
        picks.append(ranked.get(best.chunk_id, best))
    return picks
