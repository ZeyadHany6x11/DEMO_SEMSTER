"""SQLite persistence for Study Agent files, chunks, chats, artifacts and jobs.

Every query is scoped by ``owner_id``. Callers derive ``owner_id`` from the
authenticated student session, never from a client-supplied student ID.
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import UTC, datetime
from contextlib import contextmanager
from typing import Any, Iterable, Iterator

from .config import STUDY_DB_PATH


def now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _id() -> str:
    return uuid.uuid4().hex


def connect() -> sqlite3.Connection:
    STUDY_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(STUDY_DB_PATH, timeout=15)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 15000")
    return connection


@contextmanager
def session() -> Iterator[sqlite3.Connection]:
    """Commit/rollback and always close the SQLite connection."""

    connection = connect()
    try:
        with connection:
            yield connection
    finally:
        connection.close()


_SCHEMA = """
CREATE TABLE IF NOT EXISTS study_files (
    id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL,
    filename TEXT NOT NULL,
    storage_key TEXT NOT NULL,
    mime_type TEXT NOT NULL,
    size_bytes INTEGER NOT NULL,
    page_count INTEGER,
    status TEXT NOT NULL,
    processing_error TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_study_files_owner ON study_files(owner_id, created_at DESC);

CREATE TABLE IF NOT EXISTS study_collections (
    id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL,
    name TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_study_collections_owner ON study_collections(owner_id, created_at);

CREATE TABLE IF NOT EXISTS study_collection_files (
    collection_id TEXT NOT NULL REFERENCES study_collections(id) ON DELETE CASCADE,
    file_id TEXT NOT NULL REFERENCES study_files(id) ON DELETE CASCADE,
    PRIMARY KEY (collection_id, file_id)
);

CREATE TABLE IF NOT EXISTS study_document_chunks (
    id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL,
    file_id TEXT NOT NULL REFERENCES study_files(id) ON DELETE CASCADE,
    chunk_index INTEGER NOT NULL,
    content TEXT NOT NULL,
    page_number INTEGER,
    slide_number INTEGER,
    sheet_name TEXT,
    metadata_json TEXT NOT NULL DEFAULT '{}',
    embedding_json TEXT
);
CREATE INDEX IF NOT EXISTS idx_study_chunks_owner_file ON study_document_chunks(owner_id, file_id, chunk_index);

CREATE TABLE IF NOT EXISTS study_conversations (
    id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL,
    title TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_study_conversations_owner ON study_conversations(owner_id, updated_at DESC);

CREATE TABLE IF NOT EXISTS study_conversation_files (
    conversation_id TEXT NOT NULL REFERENCES study_conversations(id) ON DELETE CASCADE,
    file_id TEXT NOT NULL REFERENCES study_files(id) ON DELETE CASCADE,
    PRIMARY KEY (conversation_id, file_id)
);

CREATE TABLE IF NOT EXISTS study_messages (
    id TEXT PRIMARY KEY,
    conversation_id TEXT NOT NULL REFERENCES study_conversations(id) ON DELETE CASCADE,
    owner_id TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    content TEXT NOT NULL,
    meta_json TEXT NOT NULL DEFAULT '{}',
    artifact_id TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_study_messages_owner_conversation ON study_messages(owner_id, conversation_id, created_at);

CREATE TABLE IF NOT EXISTS study_artifacts (
    id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL,
    conversation_id TEXT,
    type TEXT NOT NULL,
    title TEXT NOT NULL,
    status TEXT NOT NULL,
    storage_key TEXT,
    metadata_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_study_artifacts_owner ON study_artifacts(owner_id, created_at DESC);

CREATE TABLE IF NOT EXISTS study_jobs (
    id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL,
    artifact_id TEXT,
    job_type TEXT NOT NULL,
    status TEXT NOT NULL,
    progress INTEGER NOT NULL DEFAULT 0,
    error TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_study_jobs_owner ON study_jobs(owner_id, created_at DESC);

CREATE TABLE IF NOT EXISTS study_attempts (
    id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL,
    artifact_id TEXT NOT NULL REFERENCES study_artifacts(id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (kind IN ('quiz', 'exam')),
    answers_json TEXT NOT NULL DEFAULT '{}',
    result_json TEXT NOT NULL DEFAULT '{}',
    score_percent INTEGER,
    awarded_marks INTEGER,
    total_marks INTEGER,
    status TEXT NOT NULL DEFAULT 'completed',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_study_attempts_artifact ON study_attempts(owner_id, artifact_id, kind, created_at DESC);

CREATE TABLE IF NOT EXISTS study_progress (
    owner_id TEXT NOT NULL,
    file_id TEXT NOT NULL,
    topic_key TEXT NOT NULL,
    label TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('completed', 'current', 'upcoming')),
    position INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (owner_id, file_id, topic_key)
);
"""


def initialize() -> None:
    with session() as connection:
        connection.executescript(_SCHEMA)


# ---------------------------------------------------------------------------
# Files
# ---------------------------------------------------------------------------


def _file_out(row: sqlite3.Row) -> dict[str, Any]:
    keys = set(row.keys())
    return {
        "id": row["id"],
        "name": row["filename"],
        "type": _ext(row["filename"]),
        "mime_type": row["mime_type"],
        "size_bytes": row["size_bytes"],
        "page_count": row["page_count"],
        "status": row["status"],
        "error": row["processing_error"],
        "collection_id": row["collection_id"] if "collection_id" in keys else None,
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _ext(filename: str) -> str:
    return filename.rsplit(".", 1)[-1].lower() if "." in filename else "file"


_FILE_SELECT = """
SELECT f.*, (
    SELECT cf.collection_id FROM study_collection_files cf WHERE cf.file_id = f.id LIMIT 1
) AS collection_id
FROM study_files f
"""


def create_file(
    *,
    owner_id: str,
    filename: str,
    storage_key: str,
    mime_type: str,
    size_bytes: int,
    status: str = "QUEUED",
    file_id: str | None = None,
) -> dict[str, Any]:
    file_id = file_id or _id()
    stamp = now_iso()
    with session() as connection:
        connection.execute(
            """INSERT INTO study_files
               (id, owner_id, filename, storage_key, mime_type, size_bytes, status, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (file_id, owner_id, filename, storage_key, mime_type, size_bytes, status, stamp, stamp),
        )
    return get_file(owner_id, file_id)  # type: ignore[return-value]


def get_file(owner_id: str, file_id: str) -> dict[str, Any] | None:
    with session() as connection:
        row = connection.execute(
            _FILE_SELECT + " WHERE f.owner_id = ? AND f.id = ?",
            (owner_id, file_id),
        ).fetchone()
    return _file_out(row) if row else None


def get_file_storage_key(owner_id: str, file_id: str) -> str | None:
    with session() as connection:
        row = connection.execute(
            "SELECT storage_key FROM study_files WHERE owner_id = ? AND id = ?",
            (owner_id, file_id),
        ).fetchone()
    return row["storage_key"] if row else None


def list_files(owner_id: str) -> list[dict[str, Any]]:
    with session() as connection:
        rows = connection.execute(
            _FILE_SELECT + " WHERE f.owner_id = ? ORDER BY f.created_at DESC",
            (owner_id,),
        ).fetchall()
    return [_file_out(row) for row in rows]


def update_file_status(
    owner_id: str,
    file_id: str,
    status: str,
    *,
    page_count: int | None = None,
    error: str | None = None,
) -> None:
    with session() as connection:
        connection.execute(
            """UPDATE study_files
               SET status = ?, page_count = COALESCE(?, page_count), processing_error = ?, updated_at = ?
               WHERE owner_id = ? AND id = ?""",
            (status, page_count, error, now_iso(), owner_id, file_id),
        )


def rename_file(owner_id: str, file_id: str, name: str) -> None:
    with session() as connection:
        connection.execute(
            "UPDATE study_files SET filename = ?, updated_at = ? WHERE owner_id = ? AND id = ?",
            (name, now_iso(), owner_id, file_id),
        )


def assign_collection(owner_id: str, file_id: str, collection_id: str | None) -> None:
    """Move one owned file into a collection (or out of all, with None).

    A file belongs to at most one course group, so any previous membership
    is replaced. Files/collections the student does not own are ignored.
    """

    with session() as connection:
        owned = connection.execute(
            "SELECT 1 FROM study_files WHERE owner_id = ? AND id = ?",
            (owner_id, file_id),
        ).fetchone()
        if owned is None:
            return
        connection.execute("DELETE FROM study_collection_files WHERE file_id = ?", (file_id,))
        if collection_id:
            collection = connection.execute(
                "SELECT 1 FROM study_collections WHERE owner_id = ? AND id = ?",
                (owner_id, collection_id),
            ).fetchone()
            if collection:
                connection.execute(
                    "INSERT OR IGNORE INTO study_collection_files (collection_id, file_id) VALUES (?, ?)",
                    (collection_id, file_id),
                )


def delete_file(owner_id: str, file_id: str) -> str | None:
    """Delete a file and every derived row. Returns the storage key to remove."""

    with session() as connection:
        row = connection.execute(
            "SELECT storage_key FROM study_files WHERE owner_id = ? AND id = ?",
            (owner_id, file_id),
        ).fetchone()
        if row is None:
            return None
        connection.execute("DELETE FROM study_progress WHERE owner_id = ? AND file_id = ?", (owner_id, file_id))
        connection.execute("DELETE FROM study_files WHERE owner_id = ? AND id = ?", (owner_id, file_id))
        return row["storage_key"]


# ---------------------------------------------------------------------------
# Collections
# ---------------------------------------------------------------------------


def create_collection(owner_id: str, name: str) -> dict[str, Any]:
    collection_id = _id()
    stamp = now_iso()
    with session() as connection:
        connection.execute(
            "INSERT INTO study_collections (id, owner_id, name, created_at) VALUES (?, ?, ?, ?)",
            (collection_id, owner_id, name, stamp),
        )
    return {"id": collection_id, "name": name, "file_count": 0, "file_ids": [], "created_at": stamp}


def _collection_out(connection: sqlite3.Connection, row: sqlite3.Row) -> dict[str, Any]:
    file_ids = [
        item["file_id"]
        for item in connection.execute(
            "SELECT cf.file_id FROM study_collection_files cf "
            "JOIN study_files f ON f.id = cf.file_id "
            "WHERE cf.collection_id = ? ORDER BY f.created_at ASC",
            (row["id"],),
        ).fetchall()
    ]
    return {
        "id": row["id"],
        "name": row["name"],
        "file_count": len(file_ids),
        "file_ids": file_ids,
        "created_at": row["created_at"],
    }


def list_collections(owner_id: str) -> list[dict[str, Any]]:
    with session() as connection:
        rows = connection.execute(
            "SELECT id, name, created_at FROM study_collections "
            "WHERE owner_id = ? ORDER BY created_at ASC",
            (owner_id,),
        ).fetchall()
        return [_collection_out(connection, row) for row in rows]


def get_collection(owner_id: str, collection_id: str) -> dict[str, Any] | None:
    with session() as connection:
        row = connection.execute(
            "SELECT id, name, created_at FROM study_collections WHERE owner_id = ? AND id = ?",
            (owner_id, collection_id),
        ).fetchone()
        return _collection_out(connection, row) if row else None


def rename_collection(owner_id: str, collection_id: str, name: str) -> dict[str, Any] | None:
    clean = " ".join(name.split())[:120]
    if not clean:
        return get_collection(owner_id, collection_id)
    with session() as connection:
        result = connection.execute(
            "UPDATE study_collections SET name = ? WHERE owner_id = ? AND id = ?",
            (clean, owner_id, collection_id),
        )
    return get_collection(owner_id, collection_id) if result.rowcount else None


def add_files_to_collection(
    owner_id: str, collection_id: str, file_ids: list[str]
) -> dict[str, Any] | None:
    """Add owned files to a course group, moving them out of any other group."""

    if get_collection(owner_id, collection_id) is None:
        return None
    for file_id in dict.fromkeys(file_ids):
        assign_collection(owner_id, file_id, collection_id)
    return get_collection(owner_id, collection_id)


def remove_file_from_collection(
    owner_id: str, collection_id: str, file_id: str
) -> dict[str, Any] | None:
    if get_collection(owner_id, collection_id) is None:
        return None
    with session() as connection:
        connection.execute(
            "DELETE FROM study_collection_files WHERE collection_id = ? AND file_id = ? "
            "AND file_id IN (SELECT id FROM study_files WHERE owner_id = ?)",
            (collection_id, file_id, owner_id),
        )
    return get_collection(owner_id, collection_id)


def delete_collection(owner_id: str, collection_id: str) -> bool:
    with session() as connection:
        result = connection.execute(
            "DELETE FROM study_collections WHERE owner_id = ? AND id = ?",
            (owner_id, collection_id),
        )
    return result.rowcount > 0


# ---------------------------------------------------------------------------
# Chunks
# ---------------------------------------------------------------------------


def replace_chunks(
    owner_id: str,
    file_id: str,
    chunks: Iterable[Any],
    embeddings: list[list[float]] | None,
) -> int:
    rows: list[tuple[Any, ...]] = []
    for index, chunk in enumerate(chunks):
        embedding = embeddings[index] if embeddings and index < len(embeddings) else None
        rows.append(
            (
                _id(),
                owner_id,
                file_id,
                index,
                chunk.content,
                chunk.page_number,
                chunk.slide_number,
                chunk.sheet_name,
                json.dumps(chunk.metadata, ensure_ascii=False),
                json.dumps(embedding) if embedding is not None else None,
            )
        )
    with session() as connection:
        connection.execute(
            "DELETE FROM study_document_chunks WHERE owner_id = ? AND file_id = ?",
            (owner_id, file_id),
        )
        connection.executemany(
            """INSERT INTO study_document_chunks
               (id, owner_id, file_id, chunk_index, content, page_number, slide_number, sheet_name, metadata_json, embedding_json)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            rows,
        )
    return len(rows)


def list_chunks(owner_id: str, file_ids: list[str] | None = None) -> list[dict[str, Any]]:
    query = (
        "SELECT c.*, f.filename FROM study_document_chunks c "
        "JOIN study_files f ON f.id = c.file_id AND f.owner_id = c.owner_id "
        "WHERE c.owner_id = ?"
    )
    params: list[Any] = [owner_id]
    if file_ids:
        placeholders = ",".join("?" for _ in file_ids)
        query += f" AND c.file_id IN ({placeholders})"
        params.extend(file_ids)
    query += " ORDER BY c.file_id, c.chunk_index"
    with session() as connection:
        rows = connection.execute(query, params).fetchall()
    chunks: list[dict[str, Any]] = []
    for row in rows:
        chunks.append(
            {
                "id": row["id"],
                "owner_id": row["owner_id"],
                "file_id": row["file_id"],
                "file_name": row["filename"],
                "chunk_index": row["chunk_index"],
                "content": row["content"],
                "page_number": row["page_number"],
                "slide_number": row["slide_number"],
                "sheet_name": row["sheet_name"],
                "metadata": json.loads(row["metadata_json"] or "{}"),
                "embedding": json.loads(row["embedding_json"]) if row["embedding_json"] else None,
            }
        )
    return chunks


# ---------------------------------------------------------------------------
# Conversations and messages
# ---------------------------------------------------------------------------


def create_conversation(owner_id: str, title: str, file_ids: list[str] | None = None) -> dict[str, Any]:
    conversation_id = _id()
    stamp = now_iso()
    with session() as connection:
        connection.execute(
            "INSERT INTO study_conversations (id, owner_id, title, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
            (conversation_id, owner_id, title or "New chat", stamp, stamp),
        )
        for file_id in file_ids or []:
            connection.execute(
                "INSERT OR IGNORE INTO study_conversation_files (conversation_id, file_id) "
                "SELECT ?, id FROM study_files WHERE owner_id = ? AND id = ?",
                (conversation_id, owner_id, file_id),
            )
    return get_conversation(owner_id, conversation_id)  # type: ignore[return-value]


def _conversation_files(connection: sqlite3.Connection, conversation_id: str) -> list[str]:
    rows = connection.execute(
        "SELECT file_id FROM study_conversation_files WHERE conversation_id = ?",
        (conversation_id,),
    ).fetchall()
    return [row["file_id"] for row in rows]


def list_conversations(owner_id: str) -> list[dict[str, Any]]:
    with session() as connection:
        rows = connection.execute(
            "SELECT * FROM study_conversations WHERE owner_id = ? ORDER BY updated_at DESC",
            (owner_id,),
        ).fetchall()
        return [
            {
                "id": row["id"],
                "title": row["title"],
                "file_ids": _conversation_files(connection, row["id"]),
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
                "messages": [],
            }
            for row in rows
        ]


def get_conversation(owner_id: str, conversation_id: str) -> dict[str, Any] | None:
    with session() as connection:
        row = connection.execute(
            "SELECT * FROM study_conversations WHERE owner_id = ? AND id = ?",
            (owner_id, conversation_id),
        ).fetchone()
        if row is None:
            return None
        return {
            "id": row["id"],
            "title": row["title"],
            "file_ids": _conversation_files(connection, row["id"]),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "messages": _messages(connection, owner_id, conversation_id),
        }


def rename_conversation(
    owner_id: str, conversation_id: str, title: str
) -> dict[str, Any] | None:
    clean = " ".join(title.split())[:200]
    if not clean:
        return get_conversation(owner_id, conversation_id)
    with session() as connection:
        result = connection.execute(
            "UPDATE study_conversations SET title = ?, updated_at = ? "
            "WHERE owner_id = ? AND id = ?",
            (clean, now_iso(), owner_id, conversation_id),
        )
    return get_conversation(owner_id, conversation_id) if result.rowcount else None


def set_conversation_files(
    owner_id: str, conversation_id: str, file_ids: list[str]
) -> dict[str, Any] | None:
    """Persist one chat's own study-context scope (owned files only)."""

    if get_conversation(owner_id, conversation_id) is None:
        return None
    with session() as connection:
        connection.execute(
            "DELETE FROM study_conversation_files WHERE conversation_id = ?",
            (conversation_id,),
        )
        for file_id in dict.fromkeys(file_ids):
            connection.execute(
                "INSERT OR IGNORE INTO study_conversation_files (conversation_id, file_id) "
                "SELECT ?, id FROM study_files WHERE owner_id = ? AND id = ?",
                (conversation_id, owner_id, file_id),
            )
        connection.execute(
            "UPDATE study_conversations SET updated_at = ? WHERE owner_id = ? AND id = ?",
            (now_iso(), owner_id, conversation_id),
        )
    return get_conversation(owner_id, conversation_id)


def delete_conversation(owner_id: str, conversation_id: str) -> bool:
    with session() as connection:
        result = connection.execute(
            "DELETE FROM study_conversations WHERE owner_id = ? AND id = ?",
            (owner_id, conversation_id),
        )
    return result.rowcount > 0


def _artifact_by_id(connection: sqlite3.Connection, owner_id: str, artifact_id: str | None) -> dict[str, Any] | None:
    if not artifact_id:
        return None
    row = connection.execute(
        "SELECT * FROM study_artifacts WHERE owner_id = ? AND id = ?",
        (owner_id, artifact_id),
    ).fetchone()
    return _artifact_out(row) if row else None


def _messages(connection: sqlite3.Connection, owner_id: str, conversation_id: str) -> list[dict[str, Any]]:
    rows = connection.execute(
        "SELECT * FROM study_messages WHERE owner_id = ? AND conversation_id = ? ORDER BY created_at, rowid",
        (owner_id, conversation_id),
    ).fetchall()
    messages: list[dict[str, Any]] = []
    for row in rows:
        meta = json.loads(row["meta_json"] or "{}")
        messages.append(
            {
                "id": row["id"],
                "role": row["role"],
                "content": row["content"],
                "citations": meta.get("citations", []),
                "tool": meta.get("tool"),
                "steps": meta.get("steps", []),
                "equation": meta.get("equation"),
                "takeaway": meta.get("takeaway"),
                "artifact": _artifact_by_id(connection, owner_id, row["artifact_id"]),
                "created_at": row["created_at"],
            }
        )
    return messages


def append_message(
    owner_id: str,
    conversation_id: str,
    role: str,
    content: str,
    meta: dict[str, Any] | None = None,
    artifact_id: str | None = None,
) -> dict[str, Any]:
    message_id = _id()
    stamp = now_iso()
    with session() as connection:
        owns = connection.execute(
            "SELECT 1 FROM study_conversations WHERE owner_id = ? AND id = ?",
            (owner_id, conversation_id),
        ).fetchone()
        if owns is None:
            raise PermissionError("Conversation not found.")
        connection.execute(
            """INSERT INTO study_messages
               (id, conversation_id, owner_id, role, content, meta_json, artifact_id, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (message_id, conversation_id, owner_id, role, content, json.dumps(meta or {}, ensure_ascii=False), artifact_id, stamp),
        )
        connection.execute(
            "UPDATE study_conversations SET updated_at = ? WHERE owner_id = ? AND id = ?",
            (stamp, owner_id, conversation_id),
        )
        if role == "user":
            # Give an untitled chat a real title from its first message,
            # ChatGPT-style, so the chat list stays readable.
            row = connection.execute(
                "SELECT title FROM study_conversations WHERE owner_id = ? AND id = ?",
                (owner_id, conversation_id),
            ).fetchone()
            if row and row["title"].strip().lower() in {"", "new chat"}:
                title = " ".join(content.split())[:80].strip()
                if title:
                    connection.execute(
                        "UPDATE study_conversations SET title = ? "
                        "WHERE owner_id = ? AND id = ?",
                        (title, owner_id, conversation_id),
                    )
        artifact = _artifact_by_id(connection, owner_id, artifact_id)
    return {
        "id": message_id,
        "role": role,
        "content": content,
        "citations": (meta or {}).get("citations", []),
        "tool": (meta or {}).get("tool"),
        "steps": (meta or {}).get("steps", []),
        "equation": (meta or {}).get("equation"),
        "takeaway": (meta or {}).get("takeaway"),
        "artifact": artifact,
        "created_at": stamp,
    }


# ---------------------------------------------------------------------------
# Artifacts, jobs, progress
# ---------------------------------------------------------------------------


def _artifact_out(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "owner_id": row["owner_id"],
        "conversation_id": row["conversation_id"],
        "type": row["type"],
        "title": row["title"],
        "status": row["status"],
        "metadata": json.loads(row["metadata_json"] or "{}"),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def create_artifact(
    owner_id: str,
    conversation_id: str | None,
    artifact_type: str,
    title: str,
    status: str,
    metadata: dict[str, Any],
) -> dict[str, Any]:
    artifact_id = _id()
    stamp = now_iso()
    with session() as connection:
        connection.execute(
            """INSERT INTO study_artifacts
               (id, owner_id, conversation_id, type, title, status, metadata_json, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (artifact_id, owner_id, conversation_id, artifact_type, title, status, json.dumps(metadata, ensure_ascii=False), stamp, stamp),
        )
        row = connection.execute("SELECT * FROM study_artifacts WHERE id = ?", (artifact_id,)).fetchone()
    return _artifact_out(row)


def list_artifacts(owner_id: str, conversation_id: str | None = None) -> list[dict[str, Any]]:
    query = "SELECT * FROM study_artifacts WHERE owner_id = ?"
    params: list[Any] = [owner_id]
    if conversation_id:
        query += " AND conversation_id = ?"
        params.append(conversation_id)
    query += " ORDER BY created_at DESC"
    with session() as connection:
        rows = connection.execute(query, params).fetchall()
    return [_artifact_out(row) for row in rows]


def get_artifact(owner_id: str, artifact_id: str) -> dict[str, Any] | None:
    with session() as connection:
        row = connection.execute(
            "SELECT * FROM study_artifacts WHERE owner_id = ? AND id = ?",
            (owner_id, artifact_id),
        ).fetchone()
    return _artifact_out(row) if row else None


def update_artifact(
    owner_id: str,
    artifact_id: str,
    *,
    status: str | None = None,
    metadata: dict[str, Any] | None = None,
    storage_key: str | None = None,
) -> dict[str, Any] | None:
    """Update an owned artifact's status, metadata and/or private storage key."""

    with session() as connection:
        row = connection.execute(
            "SELECT * FROM study_artifacts WHERE owner_id = ? AND id = ?", (owner_id, artifact_id)
        ).fetchone()
        if row is None:
            return None
        next_status = status if status is not None else row["status"]
        next_metadata = (
            json.dumps(metadata, ensure_ascii=False)
            if metadata is not None
            else row["metadata_json"]
        )
        next_storage = storage_key if storage_key is not None else row["storage_key"]
        connection.execute(
            """UPDATE study_artifacts
               SET status = ?, metadata_json = ?, storage_key = ?, updated_at = ?
               WHERE owner_id = ? AND id = ?""",
            (next_status, next_metadata, next_storage, now_iso(), owner_id, artifact_id),
        )
    return get_artifact(owner_id, artifact_id)


def get_artifact_storage_key(owner_id: str, artifact_id: str) -> str | None:
    with session() as connection:
        row = connection.execute(
            "SELECT storage_key FROM study_artifacts WHERE owner_id = ? AND id = ?",
            (owner_id, artifact_id),
        ).fetchone()
    return str(row["storage_key"]) if row and row["storage_key"] else None


def artifact_message_content(owner_id: str, artifact_id: str) -> str | None:
    """Assistant message text that produced an artifact (export fallback)."""

    with session() as connection:
        row = connection.execute(
            "SELECT content FROM study_messages "
            "WHERE owner_id = ? AND artifact_id = ? AND role = 'assistant' "
            "ORDER BY created_at DESC LIMIT 1",
            (owner_id, artifact_id),
        ).fetchone()
    return str(row["content"]) if row and row["content"] else None


def delete_artifact(owner_id: str, artifact_id: str) -> bool:
    with session() as connection:
        connection.execute(
            "DELETE FROM study_attempts WHERE owner_id = ? AND artifact_id = ?",
            (owner_id, artifact_id),
        )
        result = connection.execute(
            "DELETE FROM study_artifacts WHERE owner_id = ? AND id = ?",
            (owner_id, artifact_id),
        )
    return result.rowcount > 0


def create_attempt(
    owner_id: str,
    artifact_id: str,
    kind: str,
    answers: dict[str, Any],
    result: dict[str, Any],
    *,
    score_percent: int | None = None,
    awarded_marks: int | None = None,
    total_marks: int | None = None,
    status: str = "completed",
) -> dict[str, Any]:
    """Persist an owner-scoped quiz or exam attempt and its result payload."""

    attempt_id = _id()
    stamp = now_iso()
    with session() as connection:
        owns = connection.execute(
            "SELECT 1 FROM study_artifacts WHERE owner_id = ? AND id = ?",
            (owner_id, artifact_id),
        ).fetchone()
        if owns is None:
            raise PermissionError("Artifact not found.")
        connection.execute(
            """INSERT INTO study_attempts
               (id, owner_id, artifact_id, kind, answers_json, result_json, score_percent,
                awarded_marks, total_marks, status, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                attempt_id,
                owner_id,
                artifact_id,
                kind,
                json.dumps(answers, ensure_ascii=False),
                json.dumps(result, ensure_ascii=False),
                score_percent,
                awarded_marks,
                total_marks,
                status,
                stamp,
            ),
        )
    return {
        "id": attempt_id,
        "artifact_id": artifact_id,
        "kind": kind,
        "answers": answers,
        "result": result,
        "score_percent": score_percent,
        "awarded_marks": awarded_marks,
        "total_marks": total_marks,
        "status": status,
        "created_at": stamp,
    }


def get_latest_attempt(owner_id: str, artifact_id: str, kind: str | None = None) -> dict[str, Any] | None:
    query = "SELECT * FROM study_attempts WHERE owner_id = ? AND artifact_id = ?"
    params: list[Any] = [owner_id, artifact_id]
    if kind:
        query += " AND kind = ?"
        params.append(kind)
    query += " ORDER BY created_at DESC, rowid DESC LIMIT 1"
    with session() as connection:
        row = connection.execute(query, params).fetchone()
    if row is None:
        return None
    return {
        "id": row["id"],
        "artifact_id": row["artifact_id"],
        "kind": row["kind"],
        "answers": json.loads(row["answers_json"] or "{}"),
        "result": json.loads(row["result_json"] or "{}"),
        "score_percent": row["score_percent"],
        "awarded_marks": row["awarded_marks"],
        "total_marks": row["total_marks"],
        "status": row["status"],
        "created_at": row["created_at"],
    }


def seed_progress(owner_id: str, file_id: str, topics: list[str]) -> None:
    clean = [topic.strip()[:120] for topic in topics if topic and topic.strip()][:8]
    if not clean:
        return
    stamp = now_iso()
    with session() as connection:
        existing = connection.execute(
            "SELECT COUNT(*) AS n FROM study_progress WHERE owner_id = ? AND file_id = ?",
            (owner_id, file_id),
        ).fetchone()
        if existing and existing["n"]:
            return
        for position, label in enumerate(clean):
            status = "current" if position == 0 else "upcoming"
            connection.execute(
                """INSERT OR IGNORE INTO study_progress
                   (owner_id, file_id, topic_key, label, status, position, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (owner_id, file_id, f"topic-{position}", label, status, position, stamp),
            )


def mark_topic_completed(owner_id: str, file_id: str, increment: int = 1) -> None:
    """Advance the first incomplete topic after a study artifact is produced."""

    with session() as connection:
        rows = connection.execute(
            "SELECT topic_key, status FROM study_progress WHERE owner_id = ? AND file_id = ? ORDER BY position",
            (owner_id, file_id),
        ).fetchall()
        current_index = next((index for index, row in enumerate(rows) if row["status"] != "completed"), None)
        if current_index is None:
            return
        for offset in range(min(increment, len(rows) - current_index)):
            row = rows[current_index + offset]
            connection.execute(
                "UPDATE study_progress SET status = 'completed', updated_at = ? WHERE owner_id = ? AND file_id = ? AND topic_key = ?",
                (now_iso(), owner_id, file_id, row["topic_key"]),
            )
        if current_index + increment < len(rows):
            next_row = rows[current_index + increment]
            connection.execute(
                "UPDATE study_progress SET status = 'current', updated_at = ? WHERE owner_id = ? AND file_id = ? AND topic_key = ?",
                (now_iso(), owner_id, file_id, next_row["topic_key"]),
            )


def get_progress(owner_id: str, file_id: str | None = None) -> dict[str, Any]:
    with session() as connection:
        file_row = None
        if file_id:
            file_row = connection.execute(
                "SELECT id, filename FROM study_files WHERE owner_id = ? AND id = ?",
                (owner_id, file_id),
            ).fetchone()
        if file_id:
            rows = connection.execute(
                "SELECT * FROM study_progress WHERE owner_id = ? AND file_id = ? ORDER BY position",
                (owner_id, file_id),
            ).fetchall()
        else:
            latest = connection.execute(
                "SELECT id, filename FROM study_files WHERE owner_id = ? ORDER BY updated_at DESC LIMIT 1",
                (owner_id,),
            ).fetchone()
            file_row = latest
            rows = (
                connection.execute(
                    "SELECT * FROM study_progress WHERE owner_id = ? AND file_id = ? ORDER BY position",
                    (owner_id, latest["id"]),
                ).fetchall()
                if latest
                else []
            )
        latest_artifact = connection.execute(
            "SELECT created_at FROM study_artifacts WHERE owner_id = ? ORDER BY created_at DESC LIMIT 1",
            (owner_id,),
        ).fetchone()
    topics = [
        {"id": row["topic_key"], "label": row["label"], "status": row["status"]}
        for row in rows
    ]
    # Mark the first non-completed topic as current for display.
    if topics:
        seen_current = False
        for topic in topics:
            if topic["status"] == "current":
                seen_current = True
                break
            if topic["status"] != "completed":
                topic["status"] = "current"
                seen_current = True
                break
        if not seen_current:
            topics.append({"id": "next", "label": "Next topic", "status": "current"})
    completed = sum(1 for topic in topics if topic["status"] == "completed")
    total = len(topics)
    return {
        "file_id": file_row["id"] if file_row else None,
        "file_name": file_row["filename"] if file_row else None,
        "percent": round((completed / total) * 100) if total else 0,
        "completed": completed,
        "total": total,
        "topics": topics,
        "latest_artifact_at": latest_artifact["created_at"] if latest_artifact else None,
    }


def create_job(owner_id: str, job_type: str, artifact_id: str | None, status: str, progress: int = 0) -> dict[str, Any]:
    job_id = _id()
    stamp = now_iso()
    with session() as connection:
        connection.execute(
            """INSERT INTO study_jobs
               (id, owner_id, artifact_id, job_type, status, progress, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (job_id, owner_id, artifact_id, job_type, status, progress, stamp, stamp),
        )
    return get_job(owner_id, job_id)  # type: ignore[return-value]


def latest_job_for_artifact(owner_id: str, artifact_id: str) -> dict[str, Any] | None:
    with session() as connection:
        row = connection.execute(
            "SELECT id FROM study_jobs WHERE owner_id = ? AND artifact_id = ? "
            "ORDER BY created_at DESC LIMIT 1",
            (owner_id, artifact_id),
        ).fetchone()
    return get_job(owner_id, str(row["id"])) if row else None


def get_job(owner_id: str, job_id: str) -> dict[str, Any] | None:
    with session() as connection:
        row = connection.execute(
            "SELECT * FROM study_jobs WHERE owner_id = ? AND id = ?",
            (owner_id, job_id),
        ).fetchone()
    if row is None:
        return None
    return {
        "id": row["id"],
        "artifact_id": row["artifact_id"],
        "job_type": row["job_type"],
        "status": row["status"],
        "progress": row["progress"],
        "error": row["error"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def list_unfinished_jobs() -> list[dict[str, Any]]:
    """Every unfinished background job across owners, for startup recovery."""

    with session() as connection:
        rows = connection.execute(
            "SELECT * FROM study_jobs WHERE status NOT IN ('COMPLETED', 'FAILED', 'CANCELLED') "
            "ORDER BY created_at"
        ).fetchall()
    return [
        {
            "owner_id": row["owner_id"],
            "id": row["id"],
            "artifact_id": row["artifact_id"],
            "job_type": row["job_type"],
            "status": row["status"],
            "progress": row["progress"],
        }
        for row in rows
    ]


def list_unfinished_files() -> list[dict[str, Any]]:
    """Every file left queued/processing across owners, for startup recovery."""

    with session() as connection:
        rows = connection.execute(
            "SELECT owner_id, id, filename, storage_key, status FROM study_files "
            "WHERE status IN ('QUEUED', 'PROCESSING') ORDER BY created_at"
        ).fetchall()
    return [
        {
            "owner_id": row["owner_id"],
            "id": row["id"],
            "filename": row["filename"],
            "storage_key": row["storage_key"],
            "status": row["status"],
        }
        for row in rows
    ]


def update_job(owner_id: str, job_id: str, status: str, progress: int | None = None, error: str | None = None) -> None:
    with session() as connection:
        connection.execute(
            "UPDATE study_jobs SET status = ?, progress = COALESCE(?, progress), error = ?, updated_at = ? "
            "WHERE owner_id = ? AND id = ?",
            (status, progress, error, now_iso(), owner_id, job_id),
        )
