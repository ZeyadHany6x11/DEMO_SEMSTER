"""Shared Qwen chat-model factory for every Study Agent capability.

Only the configured model is used. There is no automatic fallback to another
provider; if rag_vendor is absent we fall back to a direct HTTP transport to
the exact same configured endpoint/model/key, nothing else.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from .config import QWEN_BASE_URL, QWEN_MODEL, api_key, ensure_vendor_path, redact


class StudyModelUnavailable(RuntimeError):
    """Raised when the configured Qwen model cannot be used."""


@dataclass
class _HttpResponse:
    content: str


class _HttpQwenChat:
    """Minimal OpenAI-compatible chat transport to the configured endpoint only."""

    def __init__(self, *, timeout: float = 90.0, max_retries: int = 2) -> None:
        self.timeout = timeout
        self.max_retries = max_retries

    def invoke(self, messages: list[Any]) -> _HttpResponse:
        key = api_key()
        if not key:
            raise StudyModelUnavailable(
                "The existing API key for api.apinex.bond is not configured in the backend environment."
            )
        payload_messages: list[dict[str, str]] = []
        for message in messages:
            if isinstance(message, dict):
                role = message.get("role")
                content = message.get("content", "")
            else:
                role = getattr(message, "type", None) or getattr(message, "role", None)
                content = getattr(message, "content", message)
            if role in {"human", "user"}:
                role = "user"
            elif role in {"ai", "assistant"}:
                role = "assistant"
            elif role == "system":
                role = "system"
            else:
                role = "user"
            payload_messages.append({"role": str(role), "content": str(content)})

        payload = {
            "model": QWEN_MODEL,
            "messages": payload_messages,
            "temperature": 0.2,
        }
        request = urllib.request.Request(
            f"{QWEN_BASE_URL.rstrip('/')}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
                "Authorization": f"Bearer {key}",
            },
            method="POST",
        )
        last_error: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                with urllib.request.urlopen(request, timeout=self.timeout) as response:  # noqa: S310 - configured provider URL
                    data = json.loads(response.read().decode("utf-8"))
                choices = data.get("choices") if isinstance(data, dict) else None
                if not choices:
                    raise StudyModelUnavailable("The model provider returned no choices.")
                content = choices[0].get("message", {}).get("content", "")
                if isinstance(content, list):
                    content = "".join(
                        str(part.get("text", "")) if isinstance(part, dict) else str(part)
                        for part in content
                    )
                return _HttpResponse(content=str(content or ""))
            except urllib.error.HTTPError as exc:
                raw = exc.read().decode("utf-8", errors="replace")
                summary = redact(raw or str(exc))
                if exc.code == 429:
                    raise StudyModelUnavailable(
                        f"The model provider rate-limited this request: {summary}"
                    ) from exc
                if exc.code in {401, 403}:
                    raise StudyModelUnavailable(
                        "The model provider rejected the configured API credentials."
                    ) from exc
                last_error = StudyModelUnavailable(
                    f"The model provider returned HTTP {exc.code}: {summary}"
                )
            except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
                last_error = StudyModelUnavailable(
                    f"The model provider could not complete the request: {redact(str(exc))}"
                )
            if attempt < self.max_retries:
                import time

                time.sleep(1.5 * (attempt + 1))
        raise last_error or StudyModelUnavailable("The model provider could not complete the request.")


@lru_cache(maxsize=1)
def get_study_llm() -> Any:
    key = api_key()
    if not key:
        raise StudyModelUnavailable(
            "The existing API key for api.apinex.bond is not configured in the backend environment."
        )
    ensure_vendor_path()
    try:
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(
            model=QWEN_MODEL,
            api_key=key,
            base_url=QWEN_BASE_URL,
            temperature=0.2,
            timeout=90,
            max_retries=2,
        )
    except Exception:
        # The vendored LangChain bundle is optional. This is the same provider,
        # model and key over a direct OpenAI-compatible HTTP request.
        return _HttpQwenChat(timeout=90.0, max_retries=2)


def try_get_study_llm() -> Any | None:
    try:
        return get_study_llm()
    except StudyModelUnavailable:
        return None


def invoke_text(llm: Any | None, system: str, user: str) -> str:
    """Invoke the chat model and return plain text."""

    if llm is None:
        raise StudyModelUnavailable(
            "The Study Assistant model is not configured. Add the existing provider key to the backend .env."
        )
    if isinstance(llm, _HttpQwenChat):
        # Direct stdlib transport: no LangChain dependency is required when the
        # vendored bundle is absent. Same endpoint, same model, same key.
        messages: list[Any] = [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ]
        response = llm.invoke(messages)
    else:
        from langchain_core.messages import HumanMessage, SystemMessage

        response = llm.invoke([SystemMessage(content=system), HumanMessage(content=user)])
    content = getattr(response, "content", response)
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and isinstance(item.get("text"), str):
                parts.append(item["text"])
        content = "".join(parts)
    text = str(content).strip()
    if not text:
        raise StudyModelUnavailable("The model returned an empty response. Please retry.")
    return text


def model_status() -> dict[str, Any]:
    return {
        "model": QWEN_MODEL,
        "base_url": QWEN_BASE_URL,
        "configured": api_key() is not None,
        "available": try_get_study_llm() is not None,
    }
