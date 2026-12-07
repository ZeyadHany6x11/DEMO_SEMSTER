"""FastAPI bridge and persistent session storage for SEMSTER's chat prototype."""

from __future__ import annotations

import json
import os
import re
import sqlite3
import threading
import uuid
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, Field, field_validator
from starlette.concurrency import run_in_threadpool
from dotenv import load_dotenv

from backend.university_rag_runtime import RagRuntime
from backend.university_records import (
    AcademicDatabaseUnavailable,
    academic_database_ready,
    get_student as get_academic_student,
    list_programs as list_academic_programs,
)
from backend.student_auth import (
    PasswordPolicyError,
    StudentAuthenticationError,
    StudentDatabaseUnavailable,
    StudentSession,
    change_student_password,
    get_student_session,
    login_student,
)


BACKEND_DIR = Path(__file__).resolve().parent
DEFAULT_CHAT_DB = BACKEND_DIR / ".data" / "chat_history.sqlite3"
RUNTIME: RagRuntime | None = None
AGENT_LOCK = threading.RLock()

load_dotenv(BACKEND_DIR / ".env", override=False)
load_dotenv(BACKEND_DIR.parent / ".env", override=False)


class ChatRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    message: str = Field(min_length=1, max_length=1200)
    session_id: str | None = Field(default=None, min_length=1, max_length=128)

    @field_validator("message")
    @classmethod
    def non_empty_message(cls, value: str) -> str:
        if not value:
            raise ValueError("Please enter a question.")
        return value


class StudentLoginRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class StudentPasswordChangeRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=8, max_length=256)


def _database_path() -> Path:
    configured = os.environ.get("SEMSTER_CHAT_DB")
    return Path(configured).expanduser().resolve() if configured else DEFAULT_CHAT_DB


def _connect() -> sqlite3.Connection:
    path = _database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=15)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 15000")
    return connection


def _initialize_history() -> None:
    with _connect() as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                session_id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                owner_id TEXT
            );
            CREATE TABLE IF NOT EXISTS messages (
                message_id TEXT PRIMARY KEY,
                session_id TEXT NOT NULL REFERENCES sessions(session_id) ON DELETE CASCADE,
                role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
                content TEXT NOT NULL,
                sources_json TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_messages_session_created
                ON messages(session_id, created_at, message_id);
            """
        )
        columns = {row["name"] for row in connection.execute("PRAGMA table_info(sessions)")}
        if "owner_id" not in columns:
            connection.execute("ALTER TABLE sessions ADD COLUMN owner_id TEXT")
        connection.execute("CREATE INDEX IF NOT EXISTS idx_sessions_owner_updated ON sessions(owner_id, updated_at DESC)")


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _load_history(session_id: str, owner_id: str) -> list[dict[str, str]]:
    with _connect() as connection:
        rows = connection.execute(
            "SELECT m.role, m.content FROM messages m JOIN sessions s ON s.session_id=m.session_id "
            "WHERE m.session_id = ? AND s.owner_id = ? ORDER BY m.created_at, m.rowid",
            (session_id, owner_id),
        ).fetchall()
    return [{"role": row["role"], "content": row["content"]} for row in rows]


def _related_previous_sources(session_id: str, message: str, answer: str) -> list[dict[str, str]]:
    with _connect() as connection:
        row = connection.execute(
            "SELECT sources_json FROM messages WHERE session_id = ? AND role = 'assistant' "
            "ORDER BY rowid DESC LIMIT 1",
            (session_id,),
        ).fetchone()
    if not row:
        return []
    try:
        previous_sources = json.loads(row["sources_json"])
    except (json.JSONDecodeError, TypeError):
        return []
    if not isinstance(previous_sources, list):
        return []

    query_terms = {
        term.casefold()
        for term in re.findall(r"[\w\u0600-\u06ff]+", message)
        if len(term) > 2
    }
    if not query_terms:
        return []
    answer_text = answer.casefold()
    mentioned_programs = _mentioned_programs(answer_text)
    if len(mentioned_programs) == 1:
        scoped_sources = [
            source
            for source in previous_sources
            if isinstance(source, dict) and _source_program_key(source.get("program")) in mentioned_programs
        ]
        if scoped_sources:
            previous_sources = scoped_sources

    ranked: list[tuple[int, dict[str, str]]] = []
    for source in previous_sources:
        if not isinstance(source, dict):
            continue
        source_text = " ".join(
            str(source.get(field, "")) for field in ("title", "snippet", "content")
        ).casefold()
        matches = sum(1 for term in query_terms if term in source_text)
        if matches:
            ranked.append((matches, source))
    ranked.sort(key=lambda item: item[0], reverse=True)
    return [source for _, source in ranked[:5]]


def _mentioned_programs(text: str) -> set[str]:
    programs: set[str] = set()
    if "data science" in text or "علوم البيانات" in text:
        programs.add("data_science")
    if "machine intelligence" in text or "ذكاء الآلة" in text or "ذكاء الالة" in text:
        programs.add("machine_intelligence")
    if "internet of things" in text or re.search(r"\biot\b", text) or "big data" in text or "انترنت الاشياء" in text:
        programs.add("iot_big_data")
    return programs


def _source_program_key(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    normalized = value.casefold().replace("_", " ").replace("-", " ")
    mentioned = _mentioned_programs(normalized)
    if len(mentioned) == 1:
        return next(iter(mentioned))
    return None


def _number_token(value: str) -> str | None:
    word_numbers = {
        "first": "1", "one": "1", "1st": "1", "second": "2", "two": "2", "2nd": "2",
        "third": "3", "three": "3", "3rd": "3", "fourth": "4", "four": "4", "4th": "4",
        "الاول": "1", "الأول": "1", "الاولى": "1", "الأولى": "1", "واحد": "1", "واحدة": "1",
        "الثاني": "2", "الثانية": "2", "اثنين": "2", "اثنان": "2",
        "الثالث": "3", "الثالثة": "3", "ثلاثة": "3", "ثلاثه": "3",
        "الرابع": "4", "الرابعة": "4", "أربعة": "4", "اربعة": "4",
    }
    return word_numbers.get(value.casefold(), value if value in {"1", "2", "3", "4"} else None)


def _requested_plan_part(message: str, part: str) -> str | None:
    text = message.casefold()
    if part == "level":
        match = re.search(r"\blevel\s*(1st|2nd|3rd|4th|first|second|third|fourth|one|two|three|four|[1-4])\b", text)
        if not match:
            match = re.search(r"المستوى\s*(الأول|الاول|الأولى|الاولى|الثاني|الثانية|الثالث|الثالثة|الرابع|الرابعة|[1-4])", text)
    else:
        match = re.search(r"\b(first|second|third|fourth|1st|2nd|3rd|4th)\s+(?:semester|term)\b", text)
        if not match:
            match = re.search(r"\b(?:semester|term)\s*(1st|2nd|3rd|4th|first|second|third|fourth|one|two|three|four|[1-4])\b", text)
        if not match:
            match = re.search(r"الفصل\s*(?:الدراسي\s*)?(الأول|الاول|الأولى|الاولى|الثاني|الثانية|الثالث|الثالثة|الرابع|الرابعة|[1-4])", text)
    return _number_token(match.group(1)) if match else None


def _scope_sources_to_question(sources: list[dict[str, str]], message: str) -> list[dict[str, str]]:
    level = _requested_plan_part(message, "level")
    semester = _requested_plan_part(message, "semester")
    if level is None and semester is None:
        return sources

    plans = [source for source in sources if source.get("type", "").casefold() == "study plan"]
    matched_plans: list[dict[str, str]] = []
    for source in plans:
        searchable = f"{source.get('id', '')} {source.get('title', '')}".casefold()
        level_match = level is None or bool(re.search(rf"level[ _·-]*{level}(?:\b|_)", searchable))
        semester_match = semester is None or bool(re.search(rf"semester[ _·-]*{semester}(?:\b|_)", searchable))
        if level_match and semester_match:
            matched_plans.append(source)
    if not matched_plans:
        return sources
    return [source for source in sources if source not in plans] + matched_plans


def _save_turn(session_id: str, owner_id: str, question: str, answer: str, sources: list[dict[str, str]]) -> None:
    timestamp = _now()
    with _connect() as connection:
        existing = connection.execute(
            "SELECT title, owner_id FROM sessions WHERE session_id = ?", (session_id,)
        ).fetchone()
        if existing:
            if existing["owner_id"] != owner_id:
                raise PermissionError("This conversation belongs to a different account.")
            title = existing["title"]
        else:
            title = question if len(question) <= 80 else question[:77].rstrip() + "…"
            connection.execute(
                "INSERT INTO sessions(session_id, title, created_at, updated_at, owner_id) VALUES (?, ?, ?, ?, ?)",
                (session_id, title, timestamp, timestamp, owner_id),
            )
        connection.executemany(
            "INSERT INTO messages(message_id, session_id, role, content, sources_json, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            [
                (str(uuid.uuid4()), session_id, "user", question, "[]", timestamp),
                (str(uuid.uuid4()), session_id, "assistant", answer, json.dumps(sources, ensure_ascii=False), timestamp),
            ],
        )
        connection.execute(
            "UPDATE sessions SET updated_at = ? WHERE session_id = ?", (timestamp, session_id)
        )


def _session_list(owner_id: str) -> list[dict[str, Any]]:
    with _connect() as connection:
        rows = connection.execute(
            "SELECT s.session_id, s.title, s.created_at, s.updated_at, COUNT(m.message_id) AS message_count "
            "FROM sessions s LEFT JOIN messages m ON m.session_id = s.session_id "
            "WHERE s.owner_id = ? GROUP BY s.session_id ORDER BY s.updated_at DESC", (owner_id,)
        ).fetchall()
    return [dict(row) for row in rows]


def _session_turns(session_id: str, owner_id: str) -> list[dict[str, Any]] | None:
    with _connect() as connection:
        session = connection.execute(
            "SELECT session_id, title, created_at, updated_at FROM sessions WHERE session_id = ? AND owner_id = ?",
            (session_id, owner_id),
        ).fetchone()
        if not session:
            return None
        rows = connection.execute(
            "SELECT role, content, sources_json, created_at FROM messages "
            "WHERE session_id = ? ORDER BY created_at, rowid",
            (session_id,),
        ).fetchall()

    turns: list[dict[str, Any]] = []
    pending_question: sqlite3.Row | None = None
    for row in rows:
        if row["role"] == "user":
            pending_question = row
        elif pending_question is not None:
            try:
                sources = json.loads(row["sources_json"])
            except (json.JSONDecodeError, TypeError):
                sources = []
            turns.append(
                {
                    "id": f"{pending_question['created_at']}-{len(turns)}",
                    "question": pending_question["content"],
                    "answer": row["content"],
                    "sources": sources if isinstance(sources, list) else [],
                }
            )
            pending_question = None
    return turns


@asynccontextmanager
async def lifespan(application: FastAPI):
    global RUNTIME
    _initialize_history()
    try:
        RUNTIME = RagRuntime.load()
        application.state.rag_ready = True
    except Exception:
        application.state.rag_ready = False
        raise
    yield
    RUNTIME = None


app = FastAPI(
    title="SEMSTER AI API",
    version="1.0.0",
    description="Personalized university answers grounded in student and official academic records.",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        origin.strip()
        for origin in os.environ.get(
            "RAG_CORS_ORIGINS",
            "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000,http://127.0.0.1:3000",
        ).split(",")
        if origin.strip()
    ],
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "X-Guest-ID"],
)


async def require_student_session(authorization: str | None = Header(default=None)) -> StudentSession:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Sign in with your student ID to continue.")
    token = authorization[7:].strip()
    if not token:
        raise HTTPException(status_code=401, detail="Your student session is invalid. Sign in again.")
    session = await run_in_threadpool(get_student_session, token)
    if session is None:
        raise HTTPException(status_code=401, detail="Your student session expired. Sign in again.")
    return session


@dataclass(frozen=True)
class ChatPrincipal:
    owner_id: str
    student_id: str | None = None


async def require_chat_principal(
    authorization: str | None = Header(default=None),
    x_guest_id: str | None = Header(default=None),
) -> ChatPrincipal:
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
        session = await run_in_threadpool(get_student_session, token) if token else None
        if session is None:
            raise HTTPException(status_code=401, detail="Your student session expired. Sign in again.")
        if session.must_change_password:
            raise HTTPException(status_code=403, detail="Change your initial password before opening SEMSTER AI.")
        return ChatPrincipal(owner_id=f"student:{session.student_id}", student_id=session.student_id)
    if x_guest_id:
        try:
            guest_id = str(uuid.UUID(x_guest_id))
        except (ValueError, AttributeError):
            guest_id = ""
        if guest_id:
            return ChatPrincipal(owner_id=f"guest:{guest_id}")
    raise HTTPException(status_code=401, detail="Sign in to SEMSTER AI to continue.")


@app.get("/api/health")
async def health() -> dict[str, Any]:
    return {
        "status": "ready" if RUNTIME is not None else "starting",
        "model": "free/muse-spark-1.3",
        "retrieval": ["structured_lookup", "hybrid", "agentic_multi_step"],
        "model_loaded": RUNTIME is not None,
        "academic_database_ready": academic_database_ready(),
    }


@app.get("/api/sessions")
async def list_sessions(principal: ChatPrincipal = Depends(require_chat_principal)) -> dict[str, Any]:
    return {"sessions": _session_list(principal.owner_id)}


@app.get("/api/sessions/{session_id}")
async def get_session(session_id: str, principal: ChatPrincipal = Depends(require_chat_principal)) -> dict[str, Any]:
    turns = _session_turns(session_id, principal.owner_id)
    if turns is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return {"session_id": session_id, "turns": turns}


@app.delete("/api/sessions/{session_id}")
async def delete_session(session_id: str, principal: ChatPrincipal = Depends(require_chat_principal)) -> dict[str, bool]:
    with _connect() as connection:
        result = connection.execute("DELETE FROM sessions WHERE session_id = ? AND owner_id = ?", (session_id, principal.owner_id))
    return {"deleted": result.rowcount > 0}


@app.get("/api/academic/programs")
async def academic_programs() -> dict[str, Any]:
    try:
        programs = await run_in_threadpool(list_academic_programs)
    except AcademicDatabaseUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return {"programs": programs}


@app.post("/api/academic/auth/login")
async def academic_login(request: StudentLoginRequest) -> dict[str, Any]:
    try:
        result = await run_in_threadpool(login_student, request.username, request.password)
    except StudentDatabaseUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if result is None:
        raise HTTPException(status_code=401, detail="The student ID or password is incorrect.")
    return result


@app.post("/api/academic/auth/change-password")
async def academic_change_password(
    request: StudentPasswordChangeRequest,
    session: StudentSession = Depends(require_student_session),
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    token = authorization[7:].strip() if authorization and authorization.lower().startswith("bearer ") else ""
    try:
        return await run_in_threadpool(
            change_student_password, token, request.current_password, request.new_password
        )
    except StudentAuthenticationError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except PasswordPolicyError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except StudentDatabaseUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.get("/api/academic/me")
async def academic_me(session: StudentSession = Depends(require_student_session)) -> dict[str, Any]:
    if session.must_change_password:
        raise HTTPException(status_code=403, detail="Change your initial password before opening your dashboard.")
    try:
        student = await run_in_threadpool(get_academic_student, session.student_id)
    except AcademicDatabaseUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if student is None:
        raise HTTPException(status_code=404, detail="Academic student record not found.")
    return student


@app.get("/api/academic/students")
async def academic_students(
    program_id: str | None = None,
    session: StudentSession = Depends(require_student_session),
) -> dict[str, Any]:
    if session.must_change_password:
        raise HTTPException(status_code=403, detail="Change your initial password before opening your dashboard.")
    try:
        student = await run_in_threadpool(get_academic_student, session.student_id)
    except AcademicDatabaseUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    students = [student] if student and (program_id is None or student["program_id"] == program_id) else []
    return {"students": students, "data_classification": "synthetic_test_data"}


@app.get("/api/academic/students/{student_id}")
async def academic_student(
    student_id: str,
    session: StudentSession = Depends(require_student_session),
) -> dict[str, Any]:
    if student_id.upper() != session.student_id:
        raise HTTPException(status_code=403, detail="You can only view your own academic record.")
    if session.must_change_password:
        raise HTTPException(status_code=403, detail="Change your initial password before opening your dashboard.")
    try:
        student = await run_in_threadpool(get_academic_student, student_id)
    except AcademicDatabaseUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if student is None:
        raise HTTPException(status_code=404, detail="Academic student record not found.")
    return student


@app.post("/api/chat")
async def chat(
    request: ChatRequest,
    principal: ChatPrincipal = Depends(require_chat_principal),
) -> dict[str, Any]:
    session_id = (request.session_id or str(uuid.uuid4())).strip()
    if not session_id:
        raise HTTPException(status_code=422, detail="Please provide a valid session_id.")
    if RUNTIME is None:
        raise HTTPException(status_code=503, detail="SEMSTER AI is not ready yet.")

    with _connect() as connection:
        existing = connection.execute("SELECT owner_id FROM sessions WHERE session_id = ?", (session_id,)).fetchone()
    if existing and existing["owner_id"] != principal.owner_id:
        raise HTTPException(status_code=404, detail="Conversation not found.")

    history = _load_history(session_id, principal.owner_id)
    student = None
    if principal.student_id:
        try:
            student = await run_in_threadpool(get_academic_student, principal.student_id)
        except AcademicDatabaseUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        if student is None:
            raise HTTPException(status_code=404, detail="Academic student record not found.")
    try:
        def invoke_assistant() -> tuple[str, list[dict[str, str]]]:
            assert RUNTIME is not None
            with AGENT_LOCK:
                return RUNTIME.ask(student, history, request.message)

        answer, sources = await run_in_threadpool(invoke_assistant)
        if not sources:
            sources = _related_previous_sources(session_id, request.message, answer)
        mentioned_programs = _mentioned_programs(answer.casefold())
        if len(mentioned_programs) == 1:
            scoped_sources = [source for source in sources if _source_program_key(source.get("program")) in mentioned_programs]
            if scoped_sources:
                sources = scoped_sources
        sources = _scope_sources_to_question(sources, request.message)
    except Exception as exc:
        if isinstance(exc, PermissionError):
            raise HTTPException(status_code=404, detail="Conversation not found.") from exc
        if "ratelimit" in type(exc).__name__.casefold() or "429" in str(exc):
            raise HTTPException(
                status_code=429,
                detail="SEMSTER AI is temporarily busy. Please wait a moment and try again.",
            ) from exc
        print(f"SEMSTER AI request failed: {type(exc).__name__}")
        raise HTTPException(
            status_code=502,
            detail=(
                "The university assistant could not complete this request. Check the configured "
                "LLM service and APINEX_API_KEY, then try again."
            ),
        ) from exc

    try:
        _save_turn(session_id, principal.owner_id, request.message, answer, sources)
    except PermissionError as exc:
        raise HTTPException(status_code=404, detail="Conversation not found.") from exc
    return {"answer": answer, "session_id": session_id, "sources": sources}
