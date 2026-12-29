#!/usr/bin/env python3
"""Rebuild the RAG embeddings and keyword index from ``backend/rag_assets/source_data``.

The source files are lists of chunks shaped like::

    {"id": "...", "page_content": "...", "metadata": {...}}

The script embeds every ``page_content`` with BGE-M3 and writes:

- ``backend/rag_assets/university_embeddings.npz`` with ``embeddings`` and
  ``metadata`` arrays.
- ``backend/rag_assets/university_keyword_index.db`` with the ``docs`` and
  ``docs_fts`` tables used by the notebook's ``TextSearchIndex``.

Model selection matches the backend: ``backend/rag_assets/bge-m3`` is used
offline when present; otherwise ``SEMSTER_EMBEDDING_MODEL`` (default
``BAAI/bge-m3``) is loaded from Hugging Face and downloaded on first use.
Set ``HF_HUB_OFFLINE=1`` if you want to force online-only environments to fail
instead of downloading.

``--fake-embeddings`` is a smoke-test option that writes deterministic vectors
without loading a model. It produces an index that is structurally valid but
semantically useless; do not use it for real answers.
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
import tempfile
from pathlib import Path
from typing import Any

import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAG_ASSETS_DIR = PROJECT_ROOT / "backend" / "rag_assets"
DEFAULT_SOURCE_DIR = RAG_ASSETS_DIR / "source_data"
DEFAULT_NPZ = RAG_ASSETS_DIR / "university_embeddings.npz"
DEFAULT_DB = RAG_ASSETS_DIR / "university_keyword_index.db"

SOURCE_FILES = [
    "data_science.json",
    "iot_big_data.json",
    "machine_intelligence.json",
    "study_plans.json",
]

TEXT_FIELDS = [
    "page_content",
    "program_name_en",
    "program_name_ar",
    "course_name_en",
    "course_name_ar",
    "study_levels_ar",
    "study_semesters_ar",
    "prerequisite_codes",
]

KEYWORD_FIELDS = [
    "program_id",
    "document_type",
    "course_code",
    "requirement_category",
    "level",
    "semester",
    "prerequisite_codes",
]

EXPECTED_DOCUMENTS = 373


def _add_vendor_path() -> None:
    vendor = PROJECT_ROOT / "backend" / "rag_vendor"
    if vendor.is_dir() and str(vendor) not in sys.path:
        sys.path.insert(0, str(vendor))


def _load_model(model_arg: str | None) -> tuple[Any, str]:
    _add_vendor_path()
    from sentence_transformers import SentenceTransformer

    local_dir = RAG_ASSETS_DIR / "bge-m3"
    if local_dir.is_dir():
        os.environ["HF_HUB_OFFLINE"] = "1"
        os.environ["TRANSFORMERS_OFFLINE"] = "1"
        return SentenceTransformer(str(local_dir), local_files_only=True), f"local snapshot {local_dir}"

    model_id = model_arg or os.getenv("SEMSTER_EMBEDDING_MODEL", "BAAI/bge-m3")
    configured = Path(model_id).expanduser()
    if configured.is_dir():
        os.environ["HF_HUB_OFFLINE"] = "1"
        os.environ["TRANSFORMERS_OFFLINE"] = "1"
        return SentenceTransformer(str(configured), local_files_only=True), f"local model {configured}"

    return SentenceTransformer(model_id), f"Hugging Face model {model_id} (download on first use)"


def _load_chunks(source_dir: Path) -> list[dict[str, Any]]:
    chunks: list[dict[str, Any]] = []
    for filename in SOURCE_FILES:
        path = source_dir / filename
        if not path.is_file():
            raise FileNotFoundError(f"Missing RAG source file: {path}")
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, list):
            raise ValueError(f"{path} must contain a JSON array of chunks")
        for index, item in enumerate(data):
            if not isinstance(item, dict):
                raise ValueError(f"{path}[{index}] is not an object")
            metadata = dict(item.get("metadata") or {})
            metadata["id"] = item.get("id", metadata.get("id"))
            metadata["page_content"] = item.get("page_content", metadata.get("page_content"))
            if not metadata.get("id") or not metadata.get("page_content"):
                raise ValueError(f"{path}[{index}] is missing id or page_content")
            chunks.append(metadata)
    return chunks


def _text(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value
    if isinstance(value, (list, dict)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def _fake_vectors(count: int, dimension: int) -> np.ndarray:
    rng = np.random.default_rng(20261229)
    vectors = rng.random((count, dimension), dtype=np.float32)
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return vectors / norms


def _build_database(db_path: Path, chunks: list[dict[str, Any]], vectors: np.ndarray) -> None:
    fd, tmp_name = tempfile.mkstemp(prefix=".university_keyword_index.", suffix=".tmp", dir=db_path.parent)
    os.close(fd)
    tmp_db = Path(tmp_name)
    connection = None
    try:
        connection = sqlite3.connect(tmp_db)
        connection.execute("PRAGMA journal_mode=MEMORY")
        connection.execute(
            """
            CREATE TABLE docs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                doc_json TEXT NOT NULL,
                vector_hash BLOB,
                "program_id" TEXT,
                "document_type" TEXT,
                "course_code" TEXT,
                "requirement_category" TEXT,
                "level" TEXT,
                "semester" TEXT,
                "prerequisite_codes" TEXT
            )
            """
        )
        for field in KEYWORD_FIELDS:
            connection.execute(f'CREATE INDEX idx_{field} ON docs ("{field}")')

        fts_columns = ", ".join(['"docid"'] + [f'"{field}"' for field in TEXT_FIELDS])
        connection.execute(
            f"CREATE VIRTUAL TABLE docs_fts USING fts5({fts_columns}, tokenize='unicode61')"
        )

        doc_rows = []
        fts_rows = []
        for index, (chunk, vector) in enumerate(zip(chunks, vectors), start=1):
            doc_json = json.dumps(chunk, ensure_ascii=False)
            doc_rows.append(
                (
                    index,
                    doc_json,
                    None,
                    _text(chunk.get("program_id")),
                    _text(chunk.get("document_type")),
                    _text(chunk.get("course_code")),
                    _text(chunk.get("requirement_category")),
                    _text(chunk.get("level")),
                    _text(chunk.get("semester")),
                    _text(chunk.get("prerequisite_codes")),
                )
            )
            fts_rows.append(
                [index]
                + [str(chunk.get(field, "") or "") for field in TEXT_FIELDS]
            )

        connection.executemany(
            """
            INSERT INTO docs
                (id, doc_json, vector_hash, program_id, document_type, course_code,
                 requirement_category, level, semester, prerequisite_codes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            doc_rows,
        )
        fts_insert_columns = ", ".join(f'"{field}"' for field in TEXT_FIELDS)
        connection.executemany(
            f"INSERT INTO docs_fts (docid, {fts_insert_columns}) "
            f"VALUES ({', '.join(['?'] * (len(TEXT_FIELDS) + 1))})",
            fts_rows,
        )
        connection.commit()
    except Exception:
        if connection is not None:
            connection.close()
        tmp_db.unlink(missing_ok=True)
        raise
    else:
        connection.close()
    os.replace(tmp_db, db_path)


def _build_npz(npz_path: Path, chunks: list[dict[str, Any]], vectors: np.ndarray) -> None:
    fd, tmp_name = tempfile.mkstemp(prefix=".university_embeddings.", suffix=".tmp.npz", dir=npz_path.parent)
    os.close(fd)
    tmp_npz = Path(tmp_name)
    try:
        np.savez(
            tmp_npz,
            embeddings=vectors.astype(np.float32, copy=False),
            metadata=json.dumps(chunks, ensure_ascii=False),
        )
    except Exception:
        tmp_npz.unlink(missing_ok=True)
        raise
    os.replace(tmp_npz, npz_path)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source-dir", type=Path, default=DEFAULT_SOURCE_DIR, help="Directory containing the four RAG source JSON files")
    parser.add_argument("--output-dir", type=Path, default=RAG_ASSETS_DIR, help="Directory for the npz and SQLite index")
    parser.add_argument("--model", default=None, help="Hugging Face model id or local model directory (default: SEMSTER_EMBEDDING_MODEL or BAAI/bge-m3)")
    parser.add_argument("--batch-size", type=int, default=32, help="Encoding batch size (default: 32)")
    parser.add_argument("--limit", type=int, default=0, help="Process only the first N chunks (0 = all)")
    parser.add_argument("--fake-embeddings", action="store_true", help="Smoke test only: write deterministic vectors without loading a model")
    parser.add_argument("--dim", type=int, default=1024, help="Embedding dimension for --fake-embeddings (default: 1024)")
    args = parser.parse_args()

    source_dir = args.source_dir.resolve()
    output_dir = args.output_dir.resolve()
    npz_path = output_dir / DEFAULT_NPZ.name
    db_path = output_dir / DEFAULT_DB.name
    output_dir.mkdir(parents=True, exist_ok=True)

    chunks = _load_chunks(source_dir)
    if args.limit > 0:
        chunks = chunks[: args.limit]
    if not chunks:
        raise SystemExit("No chunks found; nothing to build.")
    if len(chunks) != EXPECTED_DOCUMENTS and not args.fake_embeddings:
        print(f"Warning: expected {EXPECTED_DOCUMENTS} documents for the current notebook, found {len(chunks)}.")

    if args.fake_embeddings:
        vectors = _fake_vectors(len(chunks), args.dim)
        model_label = "fake embeddings (smoke test only)"
    else:
        model, model_label = _load_model(args.model)
        print(f"Loading embedding model: {model_label}")
        vectors = model.encode(
            [chunk["page_content"] for chunk in chunks],
            batch_size=args.batch_size,
            normalize_embeddings=True,
            show_progress_bar=True,
        )
        vectors = np.asarray(vectors, dtype=np.float32)

    if vectors.ndim != 2 or vectors.shape[0] != len(chunks):
        raise RuntimeError(f"Unexpected embedding shape: {vectors.shape} for {len(chunks)} chunks")
    if not np.isfinite(vectors).all():
        raise RuntimeError("Embedding model produced non-finite values")

    _build_database(db_path, chunks, vectors)
    _build_npz(npz_path, chunks, vectors)
    print(f"Documents: {len(chunks)}")
    print(f"Embeddings: {vectors.shape} {vectors.dtype}")
    print(f"Wrote {npz_path}")
    print(f"Wrote {db_path}")
    if args.fake_embeddings:
        print("WARNING: --fake-embeddings was used; these assets are not semantically usable.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())