"""Shared BGE-M3 embedding access for document ingestion and retrieval.

The project prefers a local BGE-M3 snapshot at ``backend/rag_assets/bge-m3`` and
runs offline when it is present. When that snapshot is absent, the model is
loaded from ``SEMSTER_EMBEDDING_MODEL`` (default ``BAAI/bge-m3``) from the
Hugging Face Hub on first use. If neither is available, ingestion/retrieval fall
back to keyword search and report the limitation instead of pretending semantic
vectors exist.
"""

from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import Any

from .config import RAG_ASSETS_DIR, ensure_vendor_path

_MODEL: Any | None = None
_MODEL_ATTEMPTED = False
_LOCK = threading.RLock()


def _model_dir():
    return RAG_ASSETS_DIR / "bge-m3"


def _configured_model() -> str:
    return os.getenv("SEMSTER_EMBEDDING_MODEL", "BAAI/bge-m3").strip() or "BAAI/bge-m3"


def _load_sentence_transformer(model: str | Path, local: bool) -> Any:
    from sentence_transformers import SentenceTransformer

    if local:
        return SentenceTransformer(str(model), local_files_only=True)
    return SentenceTransformer(str(model))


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
        local_dir = _model_dir()
        configured = _configured_model()
        configured_path = Path(configured).expanduser()
        if local_dir.is_dir() or configured_path.is_dir():
            model_path = local_dir if local_dir.is_dir() else configured_path
            ensure_vendor_path()
            os.environ.setdefault("HF_HUB_OFFLINE", "1")
            os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
            try:
                _MODEL = _load_sentence_transformer(model_path, local=True)
            except Exception:
                _MODEL = None
        else:
            # No local weights: allow the first run to download the model.
            ensure_vendor_path()
            try:
                _MODEL = _load_sentence_transformer(configured, local=False)
            except Exception:
                _MODEL = None
    return _MODEL