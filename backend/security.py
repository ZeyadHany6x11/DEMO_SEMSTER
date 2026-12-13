"""Cookie authentication and in-process request limits for the local API."""

from __future__ import annotations

import threading
import time
import os
from collections import defaultdict, deque

from fastapi import HTTPException, Request, Response


COOKIE_NAME = "semster_session"
SESSION_TTL_SECONDS = 8 * 60 * 60
SECURE_COOKIES = os.getenv("SEMSTER_SECURE_COOKIES", "1") != "0"


def set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        max_age=SESSION_TTL_SECONDS,
        httponly=True,
        secure=SECURE_COOKIES,
        samesite="lax",
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(key=COOKIE_NAME, path="/", httponly=True, secure=SECURE_COOKIES, samesite="lax")


def read_session_token(request: Request) -> str | None:
    token = request.cookies.get(COOKIE_NAME)
    return token.strip() if token and token.strip() else None


class RateLimiter:
    """Small process-local sliding-window limiter for login and chat routes."""

    def __init__(self, max_events: int, window_seconds: float, detail: str) -> None:
        self.max_events = max_events
        self.window_seconds = window_seconds
        self.detail = detail
        self._events: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str) -> None:
        now = time.monotonic()
        with self._lock:
            events = self._events[key]
            while events and now - events[0] >= self.window_seconds:
                events.popleft()
            if len(events) >= self.max_events:
                retry_after = max(1, int(self.window_seconds - (now - events[0])) + 1)
                raise HTTPException(
                    status_code=429,
                    detail=self.detail,
                    headers={"Retry-After": str(retry_after)},
                )
            events.append(now)

    def sweep(self) -> None:
        now = time.monotonic()
        with self._lock:
            for key in list(self._events):
                events = self._events[key]
                while events and now - events[0] >= self.window_seconds:
                    events.popleft()
                if not events:
                    del self._events[key]


login_limiter = RateLimiter(5, 10 * 60, "Too many sign-in attempts. Wait before trying again.")
# This is an app abuse limit; it does not change the separate APInex account quota.
chat_limiter = RateLimiter(30, 60, "Too many chat messages. Wait before asking again.")


def client_key(request: Request, suffix: str | None = None) -> str:
    ip = request.client.host if request.client else "unknown"
    return f"{ip}:{suffix.strip().casefold()}" if suffix and suffix.strip() else ip
