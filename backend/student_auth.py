"""Student-ID password authentication for the synthetic academic accounts."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import sqlite3
import threading
import time
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from backend.university_records import academic_database_path


PASSWORD_ITERATIONS = 310_000
SESSION_TTL_SECONDS = 8 * 60 * 60
_DUMMY_SALT = bytes.fromhex("c52c5d5bba112cc2468993fe3186a2c7")
_DUMMY_HASH = hashlib.pbkdf2_hmac("sha256", b"not-a-real-password", _DUMMY_SALT, PASSWORD_ITERATIONS)
_SESSIONS: dict[str, "StudentSession"] = {}
_SESSIONS_LOCK = threading.RLock()


class StudentDatabaseUnavailable(RuntimeError):
    pass


class StudentAuthenticationError(RuntimeError):
    pass


class PasswordPolicyError(RuntimeError):
    pass


@dataclass(frozen=True)
class StudentSession:
    student_id: str
    expires_at: float
    must_change_password: bool


def _connect() -> sqlite3.Connection:
    path: Path = academic_database_path()
    if not path.is_file():
        raise StudentDatabaseUnavailable("The academic database is not available.")
    try:
        connection = sqlite3.connect(path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 10000")
        return connection
    except sqlite3.Error as exc:
        raise StudentDatabaseUnavailable("The academic database could not be opened.") from exc


def _hash_password(password: str, salt: bytes, iterations: int) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)


def _profile(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "student_id": row["student_id"],
        "display_name": row["display_name"],
        "display_name_ar": row["display_name_ar"],
        "program_id": row["program_id"],
        "program_name": row["program_name"],
        "program_name_ar": row["program_name_ar"],
        "academic_status": row["academic_status"],
        "current_level": row["current_level"],
        "current_semester": row["current_semester"],
        "gpa": row["gpa"],
    }


def _student_row(connection: sqlite3.Connection, student_id: str) -> sqlite3.Row | None:
    return connection.execute(
        """SELECT s.student_id,s.display_name,s.display_name_ar,s.program_id,
            p.name_en AS program_name,p.name_ar AS program_name_ar,
            s.academic_status,s.current_level,s.current_semester,s.gpa
            FROM students s JOIN programs p ON p.program_id=s.program_id
            WHERE s.student_id=?""",
        (student_id,),
    ).fetchone()


def _new_session(student_id: str, must_change_password: bool) -> str:
    token = secrets.token_urlsafe(32)
    with _SESSIONS_LOCK:
        _SESSIONS[token] = StudentSession(
            student_id=student_id,
            expires_at=time.monotonic() + SESSION_TTL_SECONDS,
            must_change_password=must_change_password,
        )
    return token


def login_student(username: str, password: str) -> dict[str, Any] | None:
    student_id = username.strip().upper()
    try:
        connection = _connect()
        with closing(connection):
            credential = connection.execute(
                """SELECT c.student_id,c.salt_hex,c.password_hash_hex,c.hash_iterations,
                    c.must_change_password,s.display_name,s.display_name_ar,s.program_id,
                    p.name_en AS program_name,p.name_ar AS program_name_ar,
                    s.academic_status,s.current_level,s.current_semester,s.gpa
                    FROM student_credentials c
                    JOIN students s ON s.student_id=c.student_id
                    JOIN programs p ON p.program_id=s.program_id
                    WHERE c.student_id=?""",
                (student_id,),
            ).fetchone()
            if credential is None:
                _hash_password(password, _DUMMY_SALT, PASSWORD_ITERATIONS)
                return None
            salt = bytes.fromhex(credential["salt_hex"])
            actual = _hash_password(password, salt, int(credential["hash_iterations"]))
            expected = bytes.fromhex(credential["password_hash_hex"])
            if not hmac.compare_digest(actual, expected):
                return None
            profile = _profile(credential)
            must_change = bool(credential["must_change_password"])
    except sqlite3.Error as exc:
        raise StudentDatabaseUnavailable("The student login table is missing or unreadable. Rebuild the academic database.") from exc

    token = _new_session(student_id, must_change)
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in": SESSION_TTL_SECONDS,
        "must_change_password": must_change,
        "student": profile,
    }


def get_student_session(token: str) -> StudentSession | None:
    now = time.monotonic()
    with _SESSIONS_LOCK:
        session = _SESSIONS.get(token)
        if session is None:
            return None
        if session.expires_at <= now:
            _SESSIONS.pop(token, None)
            return None
        return session


def logout_student_session(token: str | None) -> None:
    if not token:
        return
    with _SESSIONS_LOCK:
        _SESSIONS.pop(token, None)


def sweep_expired_sessions() -> int:
    now = time.monotonic()
    with _SESSIONS_LOCK:
        expired = [token for token, session in _SESSIONS.items() if session.expires_at <= now]
        for token in expired:
            _SESSIONS.pop(token, None)
    return len(expired)


def change_student_password(token: str, current_password: str, new_password: str) -> dict[str, Any]:
    session = get_student_session(token)
    if session is None:
        raise StudentAuthenticationError("Your session expired. Sign in again.")
    if len(new_password) < 8:
        raise PasswordPolicyError("Choose a password with at least 8 characters.")
    if new_password == session.student_id:
        raise PasswordPolicyError("Your new password must be different from your student ID.")

    try:
        connection = _connect()
        with closing(connection), connection:
            credential = connection.execute(
                """SELECT salt_hex,password_hash_hex,hash_iterations
                    FROM student_credentials WHERE student_id=?""",
                (session.student_id,),
            ).fetchone()
            if credential is None:
                raise StudentDatabaseUnavailable("The student login record is missing.")
            current_hash = _hash_password(
                current_password,
                bytes.fromhex(credential["salt_hex"]),
                int(credential["hash_iterations"]),
            )
            if not hmac.compare_digest(current_hash, bytes.fromhex(credential["password_hash_hex"])):
                raise StudentAuthenticationError("The current password is incorrect.")
            if hmac.compare_digest(
                _hash_password(new_password, bytes.fromhex(credential["salt_hex"]), int(credential["hash_iterations"])),
                current_hash,
            ):
                raise PasswordPolicyError("Choose a new password you have not just used.")

            new_salt = secrets.token_bytes(16)
            new_hash = _hash_password(new_password, new_salt, int(credential["hash_iterations"]))
            connection.execute(
                """UPDATE student_credentials
                    SET salt_hex=?,password_hash_hex=?,must_change_password=0,updated_at_utc=datetime('now')
                    WHERE student_id=?""",
                (new_salt.hex(), new_hash.hex(), session.student_id),
            )
            student = _student_row(connection, session.student_id)
            if student is None:
                raise StudentDatabaseUnavailable("The student record is missing.")
            profile = _profile(student)
    except sqlite3.Error as exc:
        raise StudentDatabaseUnavailable("The student password could not be updated.") from exc

    with _SESSIONS_LOCK:
        for active_token, active_session in list(_SESSIONS.items()):
            if active_session.student_id == session.student_id:
                _SESSIONS.pop(active_token, None)
    new_token = _new_session(session.student_id, False)
    return {
        "access_token": new_token,
        "token_type": "bearer",
        "expires_in": SESSION_TTL_SECONDS,
        "must_change_password": False,
        "student": profile,
    }
