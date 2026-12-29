"""Durable background worker for file ingestion and video rendering.

Queued work is persisted in SQLite before it is enqueued in memory. On startup
the worker scans unfinished files/jobs, resets interrupted video jobs to the
queue, and resumes them. A single daemon thread keeps FastAPI request handling
non-blocking while keeping SQLite access simple and deterministic.
"""

from __future__ import annotations

import queue
import threading
import time
from pathlib import Path
from typing import Any

from . import ingestion, store
from .config import STUDY_FILES_DIR, redact

_IN_FLIGHT_LOCK = threading.Lock()
_IN_FLIGHT: set[str] = set()


class StudyWorker:
    def __init__(self) -> None:
        self._queue: "queue.Queue[tuple[str, tuple[Any, ...]]]" = queue.Queue()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._start_lock = threading.Lock()
        self._last_scan = 0.0

    # -- lifecycle ---------------------------------------------------------
    def ensure_started(self) -> None:
        with self._start_lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop.clear()
            self._thread = threading.Thread(
                target=self._run, name="semster-study-worker", daemon=True
            )
            self._thread.start()
        self._recover_pending()

    def start(self) -> None:
        self.ensure_started()

    def stop(self, timeout: float = 5.0) -> None:
        self._stop.set()
        thread = self._thread
        if thread is not None:
            thread.join(timeout=timeout)
        self._thread = None

    def _recover_pending(self) -> None:
        """Re-enqueue persisted work after a restart, without duplicating it."""

        try:
            unfinished_files = store.list_unfinished_files()
            unfinished_jobs = store.list_unfinished_jobs()
        except Exception:
            return
        for file in unfinished_files:
            path = STUDY_FILES_DIR / str(file["storage_key"])
            if path.is_file():
                self.submit_ingestion(
                    str(file["owner_id"]),
                    str(file["id"]),
                    path,
                    str(file["filename"]),
                )
            else:
                store.update_file_status(
                    str(file["owner_id"]),
                    str(file["id"]),
                    "FAILED",
                    error="The stored upload is no longer available after restart. Upload it again.",
                )
        for job in unfinished_jobs:
            if job["job_type"] != "video_render":
                continue
            if job["status"] not in {"QUEUED", "SCRIPTED"}:
                # Interrupted while generating; restart the pipeline from the queue.
                store.update_job(
                    str(job["owner_id"]),
                    str(job["id"]),
                    "QUEUED",
                    progress=min(int(job.get("progress") or 5), 25),
                    error=None,
                )
            self.submit_video_job(
                str(job["owner_id"]),
                str(job["id"]),
                str(job["artifact_id"]) if job.get("artifact_id") else None,
            )

    # -- submission --------------------------------------------------------
    def submit_ingestion(
        self, owner_id: str, file_id: str, path: Path, filename: str
    ) -> None:
        key = f"ingest:{owner_id}:{file_id}"
        self._enqueue(key, ("ingest", (owner_id, file_id, path, filename)))

    def submit_video_job(
        self, owner_id: str, job_id: str, artifact_id: str | None
    ) -> None:
        key = f"video:{owner_id}:{job_id}"
        self._enqueue(key, ("video", (owner_id, job_id, artifact_id)))

    def _enqueue(self, key: str, item: tuple[str, tuple[Any, ...]]) -> None:
        with _IN_FLIGHT_LOCK:
            if key in _IN_FLIGHT:
                return
            _IN_FLIGHT.add(key)
        self._queue.put((key, item))
        self.ensure_started()

    # -- processing --------------------------------------------------------
    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                key, (kind, args) = self._queue.get(timeout=0.75)
            except queue.Empty:
                self._periodic_scan()
                continue
            try:
                if kind == "ingest":
                    owner_id, file_id, path, filename = args
                    ingestion.ingest_file_safely(owner_id, file_id, path, filename)
                elif kind == "video":
                    owner_id, job_id, artifact_id = args
                    self._process_video(owner_id, job_id, artifact_id)
            except Exception as exc:  # pragma: no cover - defensive worker boundary
                if kind == "video":
                    owner_id, job_id, _artifact_id = args
                    self._fail_job(owner_id, job_id, str(exc))
            finally:
                with _IN_FLIGHT_LOCK:
                    _IN_FLIGHT.discard(key)

    def _process_video(self, owner_id: str, job_id: str, artifact_id: str | None) -> None:
        job = store.get_job(owner_id, job_id)
        if job is None or job["status"] in {"COMPLETED", "FAILED", "CANCELLED"}:
            return
        try:
            from . import video_render
        except Exception as exc:
            self._fail_job(owner_id, job_id, f"Video renderer unavailable: {redact(str(exc))}")
            return
        try:
            video_render.process_job(owner_id, job_id, artifact_id)
        except Exception as exc:
            after = store.get_job(owner_id, job_id)
            if after is None or after["status"] != "CANCELLED":
                self._fail_job(owner_id, job_id, redact(str(exc)))

    def _fail_job(self, owner_id: str, job_id: str, message: str) -> None:
        try:
            store.update_job(owner_id, job_id, "FAILED", error=redact(message))
            job = store.get_job(owner_id, job_id)
            if job and job.get("artifact_id"):
                artifact = store.get_artifact(owner_id, str(job["artifact_id"]))
                if artifact:
                    metadata = dict(artifact.get("metadata") or {})
                    metadata["render_state"] = "failed"
                    metadata["render_error"] = redact(message)
                    metadata["status"] = "FAILED"
                    store.update_artifact(
                        owner_id,
                        str(job["artifact_id"]),
                        status="FAILED",
                        metadata=metadata,
                    )
        except Exception:
            pass

    def _periodic_scan(self) -> None:
        now = time.monotonic()
        if now - self._last_scan < 2.0:
            return
        self._last_scan = now
        try:
            for file in store.list_unfinished_files():
                path = STUDY_FILES_DIR / str(file["storage_key"])
                if path.is_file():
                    self.submit_ingestion(
                        str(file["owner_id"]),
                        str(file["id"]),
                        path,
                        str(file["filename"]),
                    )
            for job in store.list_unfinished_jobs():
                if job["job_type"] == "video_render":
                    self.submit_video_job(
                        str(job["owner_id"]),
                        str(job["id"]),
                        str(job["artifact_id"]) if job.get("artifact_id") else None,
                    )
        except Exception:
            return


worker = StudyWorker()


def start() -> None:
    worker.start()


def stop() -> None:
    worker.stop()
