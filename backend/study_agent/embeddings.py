"""Shared BGE-M3 embedding access for document ingestion and retrieval.

The project already ships the local BGE-M3 snapshot under
``backend/rag_assets/bge-m3``. We reuse it when the Python environment can load
it; otherwise ingestion/retrieval fall back to keyword search and report the
limitation instead of pretending semantic vectors exist.
"""

from __future__ import annotations

import os
import threading
from typing import Any

from .config import RAG_ASSETS_DIR, ensure_vendor_path

_MODEL: Any | None = None
_MODEL_ATTEMPTED = False
_LOCK = threading.RLock()


def _model_dir():
    return RAG_ASSETS_DIR / "bge-m3"


def get_embedding_model() -> Any | None:
    global _MODEL, _MODEL_ATTEMPTED
    if _MODEL is not None:
        return _MODEL
    if _MODEL_ATTEMPTED:
        return None
    with _LOCK:
        if _MODEL is not None:
            return _MODEL
        if _MODEL_ATTEMPTED:
            return None
        _MODEL_ATTEMPTED = True
        model_dir = _model_dir()
        if not model_dir.is_dir():
            return None
        ensure_vendor_path()
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
        try:
            from sentence_transformers import SentenceTransformer

            _MODEL = SentenceTransformer(str(model_dir), local_files_only=True)
        except Exception:
            _MODEL = None
    return _MODEL


def use_shared_model(model: Any) -> None:
    """Allow the API process to share an already-loaded BGE-M3 model."""

    global _MODEL, _MODEL_ATTEMPTED
    if model is not None and callable(getattr(model, "encode", None)):
        _MODEL = model
        _MODEL_ATTEMPTED = True


def embeddings_available() -> bool:
    model = get_embedding_model()
    return model is not None and callable(getattr(model, "encode", None))


def embed_texts(texts: list[str]) -> list[list[float]] | None:
    if not texts:
        return []
    model = get_embedding_model()
    if model is None or not callable(getattr(model, "encode", None)):
        return None
    try:
        vectors = model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
        return [[float(value) for value in vector] for vector in vectors]
    except Exception:
        return None


def embed_query(text: str) -> list[float] | None:
    vectors = embed_texts([text])
    return vectors[0] if vectors else None
