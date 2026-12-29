"""Shared BGE-M3 embedding access for document ingestion and retrieval.

The project prefers a local BGE-M3 snapshot at ``backend/rag_assets/bge-m3`` and
runs offline when it is present. When that snapshot is absent, the model is
loaded from ``SEMSTER_EMBEDDING_MODEL`` (default ``BAAI/bge-m3``) from the
Hugging Face Hub on first use. If neither is available, ingestion/retrieval fall
back to keyword search and report the limitation instead of pretending semantic
vectors exist.
"""

from __future__ import annotations

import math
import os
import threading
import time
from pathlib import Path
from typing import Any

from .config import RAG_ASSETS_DIR, ensure_vendor_path

_MODEL: Any | None = None
_MODEL_ATTEMPTED = False
_FAILED_AT: float | None = None
# A failed load (offline first run, hub hiccup) must not disable semantic
# search forever, but retrying on every request would hammer the hub/disk.
RETRY_COOLDOWN_SECONDS = 300.0
_LOCK = threading.RLock()
_ENCODE_LOCK = threading.Lock()


def _model_dir():
    return RAG_ASSETS_DIR / "bge-m3"


def _configured_model() -> str:
    return os.getenv("SEMSTER_EMBEDDING_MODEL", "BAAI/bge-m3").strip() or "BAAI/bge-m3"


def _load_sentence_transformer(model: str | Path, local: bool) -> Any:
    from sentence_transformers import SentenceTransformer

    if local:
        return SentenceTransformer(str(model), local_files_only=True)
    return SentenceTransformer(str(model))


def use_shared_model(model: Any) -> bool:
    """Adopt an already-loaded embedding model (e.g. the RAG runtime's).

    Anything without a callable ``encode`` (a chat model, ``None``) is
    rejected and leaves the current state untouched, so a later real load
    can still happen.
    """

    global _MODEL, _MODEL_ATTEMPTED, _FAILED_AT
    if model is None or not callable(getattr(model, "encode", None)):
        return False
    with _LOCK:
        _MODEL = model
        _MODEL_ATTEMPTED = True
        _FAILED_AT = None
    return True


def embeddings_available() -> bool:
    """True only when a model is already loaded.

    Deliberately cheap: health/status checks call this and must never
    trigger a ~2.3 GB first-use download. Real work goes through
    :func:`embed_texts` / :func:`embed_query`, which load on demand.
    """

    return _MODEL is not None and callable(getattr(_MODEL, "encode", None))


def get_embedding_model() -> Any | None:
    global _MODEL, _MODEL_ATTEMPTED, _FAILED_AT
    if embeddings_available():
        return _MODEL
    with _LOCK:
        if embeddings_available():
            return _MODEL
        if _FAILED_AT is not None and time.monotonic() - _FAILED_AT < RETRY_COOLDOWN_SECONDS:
            return None
        _MODEL_ATTEMPTED = True
        local_dir = _model_dir()
        configured = _configured_model()
        configured_path = Path(configured).expanduser()
        try:
            ensure_vendor_path()
            if local_dir.is_dir() or configured_path.is_dir():
                model_path = local_dir if local_dir.is_dir() else configured_path
                os.environ.setdefault("HF_HUB_OFFLINE", "1")
                os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
                candidate = _load_sentence_transformer(model_path, local=True)
            else:
                # No local weights: allow the first real use to download.
                candidate = _load_sentence_transformer(configured, local=False)
        except Exception:
            _MODEL = None
            _FAILED_AT = time.monotonic()
            return None
        if not callable(getattr(candidate, "encode", None)):
            _MODEL = None
            _FAILED_AT = time.monotonic()
            return None
        _MODEL = candidate
        _FAILED_AT = None
        return _MODEL


def embed_texts(texts: list[str]) -> list[list[float]] | None:
    """Embed texts with normalized vectors, or ``None`` when unavailable.

    ``None`` (not an exception, not fake vectors) is the signal for callers
    to fall back to keyword search.
    """

    cleaned = [str(text or "") for text in texts]
    if not cleaned:
        return []
    model = get_embedding_model()
    if model is None:
        return None
    try:
        with _ENCODE_LOCK:
            try:
                raw = model.encode(
                    cleaned, normalize_embeddings=True, show_progress_bar=False
                )
            except TypeError:
                raw = model.encode(cleaned)
    except Exception:
        return None
    if hasattr(raw, "tolist"):
        raw = raw.tolist()
    try:
        vectors = [[float(value) for value in vector] for vector in raw]
    except (TypeError, ValueError):
        return None
    if len(vectors) != len(cleaned):
        return None
    if any(not vector or not all(math.isfinite(value) for value in vector) for vector in vectors):
        return None
    return vectors


def embed_query(query: str) -> list[float] | None:
    """Embed one query, loading the model on first real use if needed."""

    if not str(query or "").strip():
        return None
    vectors = embed_texts([query])
    return vectors[0] if vectors else None
