"""Idempotently add and backfill chat answer metadata."""

from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path

from dotenv import load_dotenv


BACKEND_DIR = Path(__file__).resolve().parents[1]
DEFAULT_CHAT_DB = BACKEND_DIR / ".data" / "chat_history.sqlite3"
load_dotenv(BACKEND_DIR / ".env", override=False)
load_dotenv(BACKEND_DIR.parent / ".env", override=False)
NEUTRAL_META = {
    "route": "none", "basis": "none", "latency_ms": 0, "warnings": [], "sources": [],
}


def chat_db_path() -> Path:
    configured = os.environ.get("SEMSTER_CHAT_DB")
    return Path(configured).expanduser().resolve() if configured else DEFAULT_CHAT_DB


def migrate() -> None:
    path = chat_db_path()
    if not path.exists():
        print(f"No chat history database at {path}; nothing to migrate.")
        return
    with sqlite3.connect(path, timeout=15) as connection:
        connection.execute("PRAGMA busy_timeout = 15000")
        tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "messages" not in tables:
            print(f"No messages table in {path}; nothing to migrate.")
            return
        columns = {row[1] for row in connection.execute("PRAGMA table_info(messages)")}
        if "meta_json" not in columns:
            connection.execute("ALTER TABLE messages ADD COLUMN meta_json TEXT")
            print("Added messages.meta_json")
        else:
            print("messages.meta_json already present")

        neutral = json.dumps(NEUTRAL_META, ensure_ascii=False)
        connection.execute(
            "UPDATE messages SET meta_json = ? WHERE role='assistant' AND (meta_json IS NULL OR meta_json='')",
            (neutral,),
        )
        rows = connection.execute(
            "SELECT message_id,sources_json FROM messages WHERE role='assistant' AND meta_json=? "
            "AND sources_json NOT IN ('[]','')",
            (neutral,),
        ).fetchall()
        promoted = 0
        for message_id, sources_json in rows:
            try:
                sources = json.loads(sources_json)
            except (json.JSONDecodeError, TypeError):
                continue
            if not isinstance(sources, list) or not sources:
                continue
            meta = {**NEUTRAL_META, "route": "hybrid", "basis": "documents", "warnings": ["Route reconstructed from stored sources."], "sources": sources}
            connection.execute(
                "UPDATE messages SET meta_json=? WHERE message_id=?",
                (json.dumps(meta, ensure_ascii=False), message_id),
            )
            promoted += 1
        connection.commit()
        print(f"Reconstructed metadata for {promoted} historical answers with sources.")


if __name__ == "__main__":
    migrate()
