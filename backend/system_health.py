"""Read-only capability checks used by the SEMSTER dashboard health card."""

from __future__ import annotations

import os
import sqlite3
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

STARTED_AT = time.monotonic()


@dataclass
class Capability:
    key: str
    ok: bool
    detail: str | None = None


def _has_tables(path: Path, required: tuple[str, ...]) -> tuple[bool, str | None]:
    if not path.is_file():
        return False, "database file missing"
    try:
        connection = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=1.0)
        try:
            tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        finally:
            connection.close()
        missing = [name for name in required if name not in tables]
        return (not missing, f"missing table: {', '.join(missing)}" if missing else None)
    except sqlite3.Error as exc:
        return False, f"database unavailable ({type(exc).__name__})"


def build_system_health(
    runtime: Any | None,
    academic_db: Path,
    chat_db: Path,
    rag_root: Path,
) -> dict[str, Any]:
    academic_ok, academic_detail = _has_tables(academic_db, ("courses", "students", "study_plans"))
    chat_ok, chat_detail = _has_tables(chat_db, ("sessions", "messages"))
    namespace = getattr(runtime, "namespace", {}) if runtime is not None else {}
    if not isinstance(namespace, dict):
        namespace = {}

    structured_ok = academic_ok
    hybrid_ok = bool(
        runtime is not None
        and (rag_root / "university_keyword_index.db").is_file()
        and namespace.get("search_university") is not None
        and namespace.get("semantic_search") is not None
    )
    model_dir = rag_root / "bge-m3"
    embedding_model = namespace.get("model")
    embedding_loaded = embedding_model is not None and callable(getattr(embedding_model, "encode", None))
    bge_ok = bool(runtime is not None and ((model_dir / "config.json").is_file() or embedding_loaded))
    chat_model_ok = bool(runtime is not None and getattr(runtime, "model", None) is not None)
    agentic_ok = bool(
        runtime is not None
        and getattr(runtime, "agent", None) is not None
        and len(getattr(runtime, "tools", ())) > 0
    )

    capabilities = [
        Capability("api", True),
        Capability("academic_db", academic_ok, academic_detail),
        Capability("chat_db", chat_ok, chat_detail),
        Capability("structured_lookup", structured_ok, None if structured_ok else "needs the academic database"),
        Capability("hybrid_index", hybrid_ok, None if hybrid_ok else "hybrid index or retrieval tools unavailable"),
        Capability("bge_m3", bge_ok, None if bge_ok else "BGE-M3 model unavailable (local snapshot or Hugging Face load failed)"),
        Capability("chat_model", chat_model_ok, None if chat_model_ok else "Muse Spark model unavailable"),
        Capability("agentic_rag", agentic_ok, None if agentic_ok else "agent or tools unavailable"),
    ]

    ready = all(capability.ok for capability in capabilities)
    critical_ready = academic_ok and structured_ok
    status = "ready" if ready else "degraded" if critical_ready else "down"
    retrieval = []
    if structured_ok:
        retrieval.append("structured_lookup")
    if hybrid_ok:
        retrieval.append("hybrid")
    if agentic_ok:
        retrieval.append("agentic_multi_step")

    return {
        "status": status,
        "version": os.getenv("SEMSTER_VERSION", "prototype"),
        "uptime_s": round(time.monotonic() - STARTED_AT, 1),
        "rag_mode": "full_agentic" if agentic_ok else "hybrid" if hybrid_ok else "structured_only",
        "capabilities": [asdict(capability) for capability in capabilities],
        # Keep the original health response fields for existing clients.
        "model": "free/muse-spark-1.3",
        "retrieval": retrieval,
        "model_loaded": chat_model_ok,
        "academic_database_ready": academic_ok,
    }
