"""FastAPI routes for the Study Agent.

All endpoints derive ownership from the authenticated student cookie or guest
header. Large binaries and full document text never enter LangGraph state.
"""

from __future__ import annotations

import hashlib
import mimetypes
import re
import uuid
from dataclasses import dataclass
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Query, Request
from fastapi.responses import FileResponse
from starlette.concurrency import run_in_threadpool

from ..security import RateLimiter, chat_limiter, read_session_token
from ..student_auth import get_student_session
from . import embeddings, ingestion, store
from .config import (
    MAX_UPLOAD_BYTES,
    STUDY_FILES_DIR,
    SUPPORTED_EXTENSIONS,
    redact,
)
from .llm import model_status
from .orchestrator import run_study_agent
from .schemas import (
    StudyArtifactOut,
    StudyChatResponse,
    StudyCollectionIn,
    StudyCollectionOut,
    StudyConversationIn,
    StudyConversationOut,
    StudyFileOut,
    StudyFilePatch,
    StudyHealthOut,
    StudyJobOut,
    StudyMessageIn,
    StudyMessageOut,
    StudyProgressOut,
)
from .agents import web_search

router = APIRouter(prefix="/api/study", tags=["study-agent"])

upload_limiter = RateLimiter(20, 10 * 60, "Too many uploads. Wait a few minutes before adding more files.")


@dataclass(frozen=True)
class StudyPrincipal:
    owner_id: str
    student_id: str | None = None


async def require_study_principal(
    request: Request,
    x_guest_id: str | None = Header(default=None),
) -> StudyPrincipal:
    token = read_session_token(request)
    if token:
        session = await run_in_threadpool(get_student_session, token)
        if session is None:
            raise HTTPException(status_code=401, detail="Your student session expired. Sign in again.")
        if session.must_change_password:
            raise HTTPException(status_code=403, detail="Change your initial password before opening the Study Agent.")
        return StudyPrincipal(owner_id=f"student:{session.student_id}", student_id=session.student_id)
    if x_guest_id:
        try:
            guest_id = str(uuid.UUID(x_guest_id))
        except (ValueError, AttributeError):
            guest_id = ""
        if guest_id:
            return StudyPrincipal(owner_id=f"guest:{guest_id}")
    raise HTTPException(status_code=401, detail="Sign in with your student ID to use the Study Agent.")


def _require_student(principal: StudyPrincipal) -> str:
    if not principal.student_id:
        raise HTTPException(status_code=403, detail="Sign in with your student ID to keep files in your library.")
    return principal.student_id


def _owner_hash(owner_id: str) -> str:
    return hashlib.sha256(owner_id.encode("utf-8")).hexdigest()[:16]


def _safe_filename(filename: str) -> str:
    base = Path(filename).name.strip()
    base = re.sub(r"[\x00-\x1f\x7f]", "", base)
    base = base.replace("\\", "_").replace("/", "_")
    if len(base) > 180:
        stem = Path(base).stem[:150]
        base = f"{stem}{Path(base).suffix}"
    return base or "document.txt"


def _storage_path(owner_id: str, file_id: str, filename: str) -> tuple[Path, str]:
    relative = f"{_owner_hash(owner_id)}/{file_id}{Path(filename).suffix.lower()}"
    return STUDY_FILES_DIR / relative, relative


@router.get("/health", response_model=StudyHealthOut)
async def study_health() -> StudyHealthOut:
    status = model_status()
    embedding_ready = embeddings.embeddings_available()
    search_ready = web_search.is_configured()
    return StudyHealthOut(
        status="ok" if status["available"] else "degraded",
        model=str(status["model"]),
        base_url=str(status["base_url"]),
        llm_configured=bool(status["configured"]),
        llm_available=bool(status["available"]),
        embeddings_available=embedding_ready,
        web_search_configured=search_ready,
        supported_extensions=sorted(SUPPORTED_EXTENSIONS),
    )


# ---------------------------------------------------------------------------
# Files and collections
# ---------------------------------------------------------------------------


@router.get("/files", response_model=list[StudyFileOut])
async def list_files(principal: StudyPrincipal = Depends(require_study_principal)) -> list[dict]:
    return await run_in_threadpool(store.list_files, principal.owner_id)


@router.get("/files/{file_id}", response_model=StudyFileOut)
async def get_file(file_id: str, principal: StudyPrincipal = Depends(require_study_principal)) -> dict:
    file = await run_in_threadpool(store.get_file, principal.owner_id, file_id)
    if file is None:
        raise HTTPException(status_code=404, detail="File not found.")
    return file


@router.get("/files/{file_id}/status", response_model=StudyFileOut)
async def file_status(file_id: str, principal: StudyPrincipal = Depends(require_study_principal)) -> dict:
    return await get_file(file_id, principal)


@router.post("/files", response_model=StudyFileOut, status_code=202)
async def upload_file(
    request: Request,
    background_tasks: BackgroundTasks,
    filename: str = Query(min_length=1, max_length=255),
    principal: StudyPrincipal = Depends(require_study_principal),
) -> dict:
    _require_student(principal)
    upload_limiter.check(principal.owner_id)
    safe_name = _safe_filename(filename)
    suffix = Path(safe_name).suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        raise HTTPException(
            status_code=415,
            detail=f"Unsupported file type. Supported: {', '.join(sorted(SUPPORTED_EXTENSIONS))}",
        )
    body = await request.body()
    if not body:
        raise HTTPException(status_code=400, detail="The uploaded file is empty.")
    if len(body) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="The file is larger than the allowed upload limit.")

    file_id = uuid.uuid4().hex
    path, relative = _storage_path(principal.owner_id, file_id, safe_name)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".upload")
    tmp_path.write_bytes(body)
    tmp_path.replace(path)

    mime_type = mimetypes.guess_type(safe_name)[0] or request.headers.get("content-type") or "application/octet-stream"
    try:
        file = await run_in_threadpool(
            store.create_file,
            owner_id=principal.owner_id,
            filename=safe_name,
            storage_key=relative,
            mime_type=mime_type,
            size_bytes=len(body),
            status="QUEUED",
            file_id=file_id,
        )
    except Exception:
        path.unlink(missing_ok=True)
        raise
    background_tasks.add_task(ingestion.ingest_file_safely, principal.owner_id, file_id, path, safe_name)
    return file


@router.post("/files/{file_id}/retry", response_model=StudyFileOut, status_code=202)
@router.post("/files/{file_id}/retry-processing", response_model=StudyFileOut, status_code=202)
async def retry_file(
    file_id: str,
    background_tasks: BackgroundTasks,
    principal: StudyPrincipal = Depends(require_study_principal),
) -> dict:
    _require_student(principal)
    file = await run_in_threadpool(store.get_file, principal.owner_id, file_id)
    if file is None:
        raise HTTPException(status_code=404, detail="File not found.")
    path = STUDY_FILES_DIR / str(await run_in_threadpool(store.get_file_storage_key, principal.owner_id, file_id))
    if not path.is_file():
        raise HTTPException(status_code=410, detail="The original file is no longer stored, upload it again.")
    await run_in_threadpool(store.update_file_status, principal.owner_id, file_id, "QUEUED")
    background_tasks.add_task(ingestion.ingest_file_safely, principal.owner_id, file_id, path, file["name"])
    return await get_file(file_id, principal)


@router.patch("/files/{file_id}", response_model=StudyFileOut)
async def patch_file(
    file_id: str,
    body: StudyFilePatch,
    principal: StudyPrincipal = Depends(require_study_principal),
) -> dict:
    _require_student(principal)
    existing = await run_in_threadpool(store.get_file, principal.owner_id, file_id)
    if existing is None:
        raise HTTPException(status_code=404, detail="File not found.")
    safe_name = _safe_filename(body.name)
    if Path(safe_name).suffix.lower() not in SUPPORTED_EXTENSIONS:
        raise HTTPException(status_code=415, detail="Rename the file with a supported extension.")
    await run_in_threadpool(store.rename_file, principal.owner_id, file_id, safe_name)
    await run_in_threadpool(store.assign_collection, principal.owner_id, file_id, body.collection_id)
    return await get_file(file_id, principal)


@router.delete("/files/{file_id}")
async def delete_file(file_id: str, principal: StudyPrincipal = Depends(require_study_principal)) -> dict:
    _require_student(principal)
    storage_key = await run_in_threadpool(store.delete_file, principal.owner_id, file_id)
    if storage_key is None:
        raise HTTPException(status_code=404, detail="File not found.")
    try:
        (STUDY_FILES_DIR / storage_key).unlink(missing_ok=True)
    except OSError:
        pass
    return {"deleted": True}


@router.get("/files/{file_id}/content")
async def file_content(file_id: str, principal: StudyPrincipal = Depends(require_study_principal)) -> FileResponse:
    file = await run_in_threadpool(store.get_file, principal.owner_id, file_id)
    if file is None:
        raise HTTPException(status_code=404, detail="File not found.")
    storage_key = await run_in_threadpool(store.get_file_storage_key, principal.owner_id, file_id)
    path = STUDY_FILES_DIR / str(storage_key)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="The original file is not available.")
    return FileResponse(path, media_type=file["mime_type"], filename=file["name"])


@router.get("/collections", response_model=list[StudyCollectionOut])
async def list_collections(principal: StudyPrincipal = Depends(require_study_principal)) -> list[dict]:
    return await run_in_threadpool(store.list_collections, principal.owner_id)


@router.post("/collections", response_model=StudyCollectionOut, status_code=201)
async def create_collection(
    body: StudyCollectionIn,
    principal: StudyPrincipal = Depends(require_study_principal),
) -> dict:
    _require_student(principal)
    name = body.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Collection name cannot be empty.")
    return await run_in_threadpool(store.create_collection, principal.owner_id, name)


@router.delete("/collections/{collection_id}")
async def delete_collection(collection_id: str, principal: StudyPrincipal = Depends(require_study_principal)) -> dict:
    _require_student(principal)
    deleted = await run_in_threadpool(store.delete_collection, principal.owner_id, collection_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Collection not found.")
    return {"deleted": True}


# ---------------------------------------------------------------------------
# Conversations
# ---------------------------------------------------------------------------


@router.post("/conversations", response_model=StudyConversationOut, status_code=201)
async def create_conversation(
    body: StudyConversationIn,
    principal: StudyPrincipal = Depends(require_study_principal),
) -> dict:
    title = (body.title or "").strip() or "New chat"
    return await run_in_threadpool(store.create_conversation, principal.owner_id, title, body.file_ids)


@router.get("/conversations", response_model=list[StudyConversationOut])
async def list_conversations(principal: StudyPrincipal = Depends(require_study_principal)) -> list[dict]:
    return await run_in_threadpool(store.list_conversations, principal.owner_id)


@router.get("/conversations/{conversation_id}", response_model=StudyConversationOut)
async def get_conversation(conversation_id: str, principal: StudyPrincipal = Depends(require_study_principal)) -> dict:
    conversation = await run_in_threadpool(store.get_conversation, principal.owner_id, conversation_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return conversation


@router.delete("/conversations/{conversation_id}")
async def delete_conversation(conversation_id: str, principal: StudyPrincipal = Depends(require_study_principal)) -> dict:
    deleted = await run_in_threadpool(store.delete_conversation, principal.owner_id, conversation_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return {"deleted": True}


@router.get("/conversations/{conversation_id}/messages", response_model=list[StudyMessageOut])
async def list_messages(conversation_id: str, principal: StudyPrincipal = Depends(require_study_principal)) -> list[dict]:
    conversation = await run_in_threadpool(store.get_conversation, principal.owner_id, conversation_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return conversation["messages"]


@router.post("/conversations/{conversation_id}/messages", response_model=StudyChatResponse)
async def send_message(
    conversation_id: str,
    body: StudyMessageIn,
    principal: StudyPrincipal = Depends(require_study_principal),
) -> dict:
    chat_limiter.check(f"study:{principal.owner_id}")
    conversation = await run_in_threadpool(store.get_conversation, principal.owner_id, conversation_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")

    history = [
        {"role": str(message["role"]), "content": str(message["content"])}
        for message in conversation["messages"][-10:]
    ]
    effective_file_ids = body.file_ids or conversation["file_ids"]
    try:
        output = await run_in_threadpool(
            run_study_agent,
            owner_id=principal.owner_id,
            message=body.message,
            history=history,
            file_ids=effective_file_ids,
            agent_hint=body.agent,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"The Study Agent could not complete this request: {redact(str(exc))}",
        ) from exc

    user_message = await run_in_threadpool(
        store.append_message, principal.owner_id, conversation_id, "user", body.message
    )
    artifact_id: str | None = None
    if output.artifact_type and output.artifact_title:
        artifact = await run_in_threadpool(
            store.create_artifact,
            principal.owner_id,
            conversation_id,
            output.artifact_type,
            output.artifact_title,
            output.artifact_status,
            output.artifact_metadata,
        )
        artifact_id = str(artifact["id"])
        if output.artifact_type == "video_plan":
            await run_in_threadpool(
                store.create_job, principal.owner_id, "video_render", artifact_id, "SCRIPTED", 25
            )
        if output.artifact_type in {"quiz", "exam", "summary"}:
            for file_id in output.artifact_metadata.get("file_ids", []):
                await run_in_threadpool(store.mark_topic_completed, principal.owner_id, str(file_id), 1)

    assistant_message = await run_in_threadpool(
        store.append_message,
        principal.owner_id,
        conversation_id,
        "assistant",
        output.content,
        output.meta(),
        artifact_id,
    )
    # Update file scope on the conversation when the student explicitly sent a selection.
    if body.file_ids:
        await run_in_threadpool(_set_conversation_files, principal.owner_id, conversation_id, body.file_ids)
    return {
        "conversation_id": conversation_id,
        "user_message": user_message,
        "message": assistant_message,
    }


def _set_conversation_files(owner_id: str, conversation_id: str, file_ids: list[str]) -> None:
    with store.session() as connection:
        owns = connection.execute(
            "SELECT 1 FROM study_conversations WHERE owner_id = ? AND id = ?",
            (owner_id, conversation_id),
        ).fetchone()
        if owns is None:
            return
        connection.execute("DELETE FROM study_conversation_files WHERE conversation_id = ?", (conversation_id,))
        for file_id in file_ids:
            connection.execute(
                "INSERT OR IGNORE INTO study_conversation_files (conversation_id, file_id) "
                "SELECT ?, id FROM study_files WHERE owner_id = ? AND id = ?",
                (conversation_id, owner_id, file_id),
            )


# ---------------------------------------------------------------------------
# Artifacts, progress, jobs
# ---------------------------------------------------------------------------


@router.get("/artifacts", response_model=list[StudyArtifactOut])
async def list_artifacts(
    conversation_id: str | None = Query(default=None),
    principal: StudyPrincipal = Depends(require_study_principal),
) -> list[dict]:
    return await run_in_threadpool(store.list_artifacts, principal.owner_id, conversation_id)


@router.get("/artifacts/{artifact_id}", response_model=StudyArtifactOut)
async def get_artifact(artifact_id: str, principal: StudyPrincipal = Depends(require_study_principal)) -> dict:
    artifact = await run_in_threadpool(store.get_artifact, principal.owner_id, artifact_id)
    if artifact is None:
        raise HTTPException(status_code=404, detail="Artifact not found.")
    return artifact


@router.delete("/artifacts/{artifact_id}")
async def delete_artifact(artifact_id: str, principal: StudyPrincipal = Depends(require_study_principal)) -> dict:
    deleted = await run_in_threadpool(store.delete_artifact, principal.owner_id, artifact_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Artifact not found.")
    return {"deleted": True}


@router.get("/progress", response_model=StudyProgressOut)
async def progress(
    file_id: str | None = Query(default=None),
    principal: StudyPrincipal = Depends(require_study_principal),
) -> dict:
    return await run_in_threadpool(store.get_progress, principal.owner_id, file_id)


@router.get("/jobs/{job_id}", response_model=StudyJobOut)
async def get_job(job_id: str, principal: StudyPrincipal = Depends(require_study_principal)) -> dict:
    job = await run_in_threadpool(store.get_job, principal.owner_id, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found.")
    return job


@router.post("/jobs/{job_id}/cancel", response_model=StudyJobOut)
async def cancel_job(job_id: str, principal: StudyPrincipal = Depends(require_study_principal)) -> dict:
    job = await run_in_threadpool(store.get_job, principal.owner_id, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found.")
    if job["status"] in {"COMPLETED", "FAILED", "CANCELLED"}:
        return job
    await run_in_threadpool(store.update_job, principal.owner_id, job_id, "CANCELLED")
    updated = await run_in_threadpool(store.get_job, principal.owner_id, job_id)
    return updated or job
