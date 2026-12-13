"""Append-only, privacy-minimal route and latency measurements."""

from __future__ import annotations

import csv
import hashlib
import os
import sqlite3
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


BACKEND_DIR = Path(__file__).resolve().parent
DEFAULT_LOG_DB = BACKEND_DIR / ".data" / "request_log.sqlite3"
_LOCK = threading.Lock()


def _db_path() -> Path:
    configured = os.environ.get("SEMSTER_REQUEST_LOG_DB")
    return Path(configured).expanduser().resolve() if configured else DEFAULT_LOG_DB


def _connect() -> sqlite3.Connection:
    path = _db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=15)
    connection.execute("PRAGMA busy_timeout = 15000")
    connection.execute(
        """CREATE TABLE IF NOT EXISTS request_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            owner_hash TEXT,
            route TEXT NOT NULL,
            basis TEXT NOT NULL,
            latency_ms REAL NOT NULL,
            source_count INTEGER NOT NULL,
            warning_count INTEGER NOT NULL,
            language TEXT,
            message_len INTEGER
        )"""
    )
    return connection


def _owner_hash(owner_id: str | None) -> str | None:
    if not owner_id:
        return None
    return hashlib.sha256(owner_id.encode("utf-8")).hexdigest()[:16]


def log_request(owner_id: str | None, meta: dict[str, Any], message: str, language: str) -> None:
    """Never fail a response because metrics could not be recorded."""
    try:
        sources = meta.get("sources", [])
        warnings = meta.get("warnings", [])
        with _LOCK, _connect() as connection:
            connection.execute(
                "INSERT INTO request_log(created_at, owner_hash, route, basis, latency_ms, source_count, warning_count, language, message_len) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    datetime.now(UTC).isoformat(), _owner_hash(owner_id),
                    str(meta.get("route", "none")), str(meta.get("basis", "none")),
                    float(meta.get("latency_ms", 0)), len(sources) if isinstance(sources, list) else 0,
                    len(warnings) if isinstance(warnings, list) else 0, language, len(message),
                ),
            )
            connection.commit()
    except sqlite3.Error:
        return


def latency_by_route() -> dict[str, dict[str, float]]:
    with _connect() as connection:
        rows = connection.execute("SELECT route, latency_ms FROM request_log").fetchall()
    buckets: dict[str, list[float]] = {}
    for route, latency in rows:
        buckets.setdefault(str(route), []).append(float(latency))
    result: dict[str, dict[str, float]] = {}
    for route, values in buckets.items():
        values.sort()
        count = len(values)
        p95 = values[min(count - 1, int(round(0.95 * (count - 1))))]
        result[route] = {"count": count, "mean_ms": round(sum(values) / count, 1), "p95_ms": round(p95, 1)}
    return result


def export_csv(target: Path | None = None) -> Path:
    output = target or (BACKEND_DIR / ".data" / "request_log.csv")
    output.parent.mkdir(parents=True, exist_ok=True)
    with _connect() as connection:
        rows = connection.execute(
            "SELECT created_at, route, basis, latency_ms, source_count, warning_count, language, message_len "
            "FROM request_log ORDER BY id"
        ).fetchall()
    with output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["created_at", "route", "basis", "latency_ms", "source_count", "warning_count", "language", "message_len"])
        writer.writerows(rows)
    return output
