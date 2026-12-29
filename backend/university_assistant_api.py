"""FastAPI bridge and persistent session storage for SEMSTER's chat prototype."""

from __future__ import annotations

import asyncio
import hmac
import json
import os
import re
import sqlite3
import threading
import time
import uuid
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator
from starlette.concurrency import run_in_threadpool
from dotenv import load_dotenv

from backend.answer_meta import legacy_answer_meta, make_answer_meta
from backend.system_health import build_system_health
from backend.university_rag_runtime import DEFAULT_RAG_ROOT, RagRuntime
from backend.university_records import (
    AcademicDatabaseUnavailable,
    academic_database_path,
    extract_plan_part,
    get_student as get_academic_student,
    list_programs as list_academic_programs,
    normalize_academic_text,
)
from backend.student_auth import (
    PasswordPolicyError,
    StudentAuthenticationError,
    StudentDatabaseUnavailable,
    StudentSession,
    change_student_password,
    get_student_session,
    login_student,
    logout_student_session,
    sweep_expired_sessions,
)
from backend.security import (
    chat_limiter,
    clear_session_cookie,
    client_key,
    login_limiter,
    read_session_token,
    set_session_cookie,
)
from backend.study_agent import embeddings as study_embeddings
from backend.study_agent import store as study_store
from backend.study_agent import worker as study_worker
from backend.study_agent.api import router as study_router


BACKEND_DIR = Path(__file__).resolve().parent
DEFAULT_CHAT_DB = BACKEND_DIR / ".data" / "chat_history.sqlite3"
RUNTIME: RagRuntime | None = None
RAG_LOAD_ERROR: str | None = None
AGENT_LOCK = threading.RLock()

load_dotenv(BACKEND_DIR / ".env", override=False)
load_dotenv(BACKEND_DIR.parent / ".env", override=False)


class ChatRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    message: str = Field(min_length=1, max_length=1200)
    session_id: str | None = Field(default=None, min_length=1, max_length=128)
    response_mode: Literal["fast", "balanced", "deep"] = "balanced"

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


def _safe_error_summary(exc: Exception) -> str:
    summary = " ".join(str(exc).split())
    for name in ("APINEX_API_KEY", "OPENAI_API_KEY", "SEMSTER_ADMIN_TOKEN"):
        secret = os.environ.get(name)
        if secret:
            summary = summary.replace(secret, "[redacted]")
    return (summary or "no additional error detail")[:240]


def _retry_after_seconds(exc: Exception, default: int = 60) -> int:
    response = getattr(exc, "response", None)
    headers = getattr(response, "headers", None)
    value = headers.get("retry-after") if headers is not None else None
    try:
        return max(1, int(float(value))) if value is not None else default
    except (TypeError, ValueError):
        return default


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
                meta_json TEXT,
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
        message_columns = {row["name"] for row in connection.execute("PRAGMA table_info(messages)")}
        if "meta_json" not in message_columns:
            connection.execute("ALTER TABLE messages ADD COLUMN meta_json TEXT")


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


def _mentioned_programs(text: str) -> set[str]:
    text = normalize_academic_text(text)
    programs: set[str] = set()
    if "data science" in text or "علوم البيانات" in text or "علوم بيانات" in text:
        programs.add("data_science")
    if "machine intelligence" in text or "ذكاء الالة" in text:
        programs.add("machine_intelligence")
    if "internet of things" in text or re.search(r"\biot\b", text) or "big data" in text or "انترنت الاشياء" in text or "بيانات ضخمة" in text:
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


def _requested_plan_part(message: str, part: str) -> str | None:
    number = extract_plan_part(message, part)
    return str(number) if number is not None else None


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
    return [source for source in sources if source not in plans] + matched_plans


def _save_turn(
    session_id: str,
    owner_id: str,
    question: str,
    answer: str,
    sources: list[dict[str, str]],
    meta: dict[str, Any],
) -> None:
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
            "INSERT INTO messages(message_id, session_id, role, content, sources_json, meta_json, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            [
                (str(uuid.uuid4()), session_id, "user", question, "[]", None, timestamp),
                (
                    str(uuid.uuid4()), session_id, "assistant", answer,
                    json.dumps(sources, ensure_ascii=False),
                    json.dumps(meta, ensure_ascii=False), timestamp,
                ),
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
            "SELECT role, content, sources_json, meta_json, created_at FROM messages "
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
            try:
                meta = json.loads(row["meta_json"]) if row["meta_json"] else None
            except (json.JSONDecodeError, TypeError):
                meta = None
            if not isinstance(meta, dict):
                meta = legacy_answer_meta(sources if isinstance(sources, list) else [])
            turns.append(
                {
                    "id": f"{pending_question['created_at']}-{len(turns)}",
                    "question": pending_question["content"],
                    "answer": row["content"],
                    "sources": sources if isinstance(sources, list) else [],
                    "meta": meta,
                }
            )
            pending_question = None
    return turns


@asynccontextmanager
async def lifespan(application: FastAPI):
    global RUNTIME, RAG_LOAD_ERROR
    _initialize_history()
    study_store.initialize()
    # Optional legacy RAG runtime: missing assets, missing vendored deps or
    # unreadable local files must not prevent auth, core APIs or the Study
    # Assistant from starting. Chat returns a clear 503 until it is ready.
    try:
        RUNTIME = RagRuntime.load()
        RAG_LOAD_ERROR = None
        application.state.rag_ready = True
        application.state.rag_error = None
        # RUNTIME.model is the chat model; the loaded BGE-M3 embedding model lives in the notebook namespace.
        namespace = RUNTIME.namespace if isinstance(getattr(RUNTIME, "namespace", None), dict) else {}
        study_embeddings.use_shared_model(namespace.get("model"))
    except Exception as exc:
        RUNTIME = None
        RAG_LOAD_ERROR = _safe_error_summary(exc)
        application.state.rag_ready = False
        application.state.rag_error = RAG_LOAD_ERROR
        print(
            "SEMSTER AI optional RAG runtime is unavailable; auth, records and the Study Assistant "
            f"remain available. Reason: {RAG_LOAD_ERROR}"
        )
    # Start durable background processing only after the optional embedding
    # runtime had its chance to load, so recovered files can use BGE-M3.
    study_worker.start()
    async def sweep_sessions() -> None:
        while True:
            await asyncio.sleep(600)
            sweep_expired_sessions()
            login_limiter.sweep()
            chat_limiter.sweep()

    sweeper = asyncio.create_task(sweep_sessions())
    try:
        yield
    finally:
        sweeper.cancel()
        try:
            await sweeper
        except asyncio.CancelledError:
            pass
        study_worker.stop()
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
            "http://localhost:8080,http://127.0.0.1:8080",
        ).split(",")
        if origin.strip()
    ],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Content-Type", "X-Guest-ID", "X-Admin-Token"],
)
app.include_router(study_router)


async def require_student_session(request: Request) -> StudentSession:
    token = read_session_token(request)
    if not token:
        raise HTTPException(status_code=401, detail="Sign in with your student ID to continue.")
    session = await run_in_threadpool(get_student_session, token)
    if session is None:
        raise HTTPException(status_code=401, detail="Your student session expired. Sign in again.")
    return session


@dataclass(frozen=True)
class ChatPrincipal:
    owner_id: str
    student_id: str | None = None


async def require_chat_principal(
    request: Request,
    x_guest_id: str | None = Header(default=None),
) -> ChatPrincipal:
    token = read_session_token(request)
    if token:
        session = await run_in_threadpool(get_student_session, token)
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


def require_local_or_admin(
    request: Request,
    x_admin_token: str | None = Header(default=None),
) -> None:
    address = request.client.host if request.client else ""
    local = address in {"127.0.0.1", "::1"} or address.startswith("127.")
    expected = os.environ.get("SEMSTER_ADMIN_TOKEN", "")
    if local or (expected and x_admin_token and hmac.compare_digest(expected, x_admin_token)):
        return
    raise HTTPException(status_code=403, detail="This local operations endpoint is not available to this client.")


@app.get("/api/health")
async def health() -> dict[str, Any]:
    payload = build_system_health(
        runtime=RUNTIME,
        academic_db=academic_database_path(),
        chat_db=_database_path(),
        rag_root=DEFAULT_RAG_ROOT,
    )
    payload["rag_runtime_ready"] = RUNTIME is not None
    payload["rag_error"] = RAG_LOAD_ERROR
    return payload


@app.get("/api/admin/request-log/latency")
async def request_latency(_: None = Depends(require_local_or_admin)) -> dict[str, Any]:
    from backend.request_log import latency_by_route

    return {"latency_by_route": latency_by_route()}


@app.get("/api/admin/request-log.csv")
async def request_log_csv(_: None = Depends(require_local_or_admin)) -> FileResponse:
    from backend.request_log import export_csv

    return FileResponse(export_csv(), media_type="text/csv", filename="request_log.csv")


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
async def academic_login(payload: StudentLoginRequest, request: Request, response: Response) -> dict[str, Any]:
    login_limiter.check(client_key(request, payload.username.strip().upper()))
    try:
        result = await run_in_threadpool(login_student, payload.username, payload.password)
    except StudentDatabaseUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if result is None:
        raise HTTPException(status_code=401, detail="The student ID or password is incorrect.")
    set_session_cookie(response, result["access_token"])
    result.pop("access_token", None)
    result.pop("token_type", None)
    return result


@app.post("/api/academic/auth/logout")
async def academic_logout(request: Request, response: Response) -> dict[str, bool]:
    logout_student_session(read_session_token(request))
    clear_session_cookie(response)
    return {"ok": True}


@app.post("/api/academic/auth/change-password")
async def academic_change_password(
    payload: StudentPasswordChangeRequest,
    request: Request,
    response: Response,
    session: StudentSession = Depends(require_student_session),
) -> dict[str, Any]:
    token = read_session_token(request)
    if not token:
        raise HTTPException(status_code=401, detail="Please sign in again.")
    try:
        result = await run_in_threadpool(change_student_password, token, payload.current_password, payload.new_password)
    except StudentAuthenticationError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except PasswordPolicyError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except StudentDatabaseUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    set_session_cookie(response, result["access_token"])
    result.pop("access_token", None)
    result.pop("token_type", None)
    return result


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
    http_request: Request,
    principal: ChatPrincipal = Depends(require_chat_principal),
) -> dict[str, Any]:
    limiter_key = f"student:{principal.student_id}" if principal.student_id else client_key(http_request)
    chat_limiter.check(limiter_key)
    session_id = (request.session_id or str(uuid.uuid4())).strip()
    if not session_id:
        raise HTTPException(status_code=422, detail="Please provide a valid session_id.")
    if RUNTIME is None:
        reason = RAG_LOAD_ERROR or "the optional retrieval runtime is not available"
        raise HTTPException(
            status_code=503,
            detail=f"SEMSTER AI retrieval is not available right now: {reason}. Sign-in and Study Assistant remain available.",
        )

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
        def invoke_assistant() -> tuple[str, list[dict[str, str]], str]:
            assert RUNTIME is not None
            with AGENT_LOCK:
                return RUNTIME.ask(student, history, request.message, request.response_mode)

        started_at = time.perf_counter()
        answer, sources, route = await run_in_threadpool(invoke_assistant)
        mentioned_programs = _mentioned_programs(request.message.casefold())
        if len(mentioned_programs) == 1:
            requested_program = next(iter(mentioned_programs))
            sources = [
                source for source in sources
                if source.get("type") == "student_record"
                or _source_program_key(source.get("program")) == requested_program
            ]
        sources = _scope_sources_to_question(sources, request.message)
        meta = make_answer_meta(
            route=route,
            sources=sources,
            latency_ms=(time.perf_counter() - started_at) * 1000,
        ).to_dict()
    except Exception as exc:
        if isinstance(exc, PermissionError):
            raise HTTPException(status_code=404, detail="Conversation not found.") from exc
        exception_name = type(exc).__name__.casefold()
        exception_text = str(exc).casefold()
        if "ratelimit" in exception_name or "429" in exception_text:
            retry_after = _retry_after_seconds(exc)
            raise HTTPException(
                status_code=429,
                detail="The model provider reached its request limit. Wait for its rate-limit window to reset, then try again.",
                headers={"Retry-After": str(retry_after)},
            ) from exc
        if isinstance(exc, sqlite3.Error):
            print(f"SEMSTER AI local database failure [{type(exc).__name__}]: {_safe_error_summary(exc)}")
            if "locked" in exception_text or "busy" in exception_text:
                raise HTTPException(
                    status_code=503,
                    detail="The local academic database is busy. Wait a few seconds and try again.",
                ) from exc
            raise HTTPException(
                status_code=503,
                detail="A local academic/search database is unavailable. Please retry; check the backend log if this continues.",
            ) from exc
        if "timeout" in exception_name or "timed out" in exception_text:
            print(f"SEMSTER AI timeout [{type(exc).__name__}]: {_safe_error_summary(exc)}")
            raise HTTPException(
                status_code=504,
                detail="The answer service took too long to respond. Please try again shortly.",
            ) from exc
        if "authentication" in exception_name or "401" in exception_text:
            print(f"SEMSTER AI provider authentication failure [{type(exc).__name__}]: {_safe_error_summary(exc)}")
            raise HTTPException(
                status_code=502,
                detail="The model provider rejected the configured API credentials. Check the project key and provider account.",
            ) from exc
        print(f"SEMSTER AI request failed [{type(exc).__name__}]: {_safe_error_summary(exc)}")
        raise HTTPException(
            status_code=502,
            detail="SEMSTER AI could not complete this request. Please retry. If it continues, check the sanitized error in the backend terminal.",
        ) from exc

    try:
        _save_turn(session_id, principal.owner_id, request.message, answer, sources, meta)
    except PermissionError as exc:
        raise HTTPException(status_code=404, detail="Conversation not found.") from exc
    from backend.request_log import log_request

    language = "ar" if re.search(r"[\u0600-\u06ff]", request.message) else "en"
    log_request(principal.owner_id, meta, request.message, language)
    return {"answer": answer, "session_id": session_id, "sources": sources, "meta": meta}
