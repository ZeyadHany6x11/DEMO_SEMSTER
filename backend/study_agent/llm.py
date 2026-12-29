"""Shared Qwen chat-model factory for every Study Agent capability.

Only the configured model is used. There is no automatic fallback to another
provider; if rag_vendor is absent we fall back to a direct HTTP transport to
the exact same configured endpoint/model/key, nothing else.
"""

from __future__ import annotations

import json
import random
import re
import time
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


def _retry_delay(attempt: int, retry_after: str | None) -> float:
    """Exponential backoff with jitter, honoring a numeric Retry-After."""

    delay = 1.5 * (2**attempt)
    if retry_after:
        try:
            delay = max(delay, float(retry_after))
        except ValueError:
            pass
    return min(delay, 30.0) + random.uniform(0, 0.5)


class _HttpQwenChat:
    """Minimal OpenAI-compatible chat transport to the configured endpoint only."""

    def __init__(self, *, timeout: float = 90.0, max_retries: int = 2) -> None:
        self.timeout = timeout
        self.max_retries = max_retries

    def invoke(self, messages: list[Any], *, temperature: float = 0.2, max_tokens: int = 4096) -> _HttpResponse:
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
            "temperature": temperature,
            "max_tokens": max_tokens,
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
                    last_error = StudyModelUnavailable(
                        f"The model provider rate-limited this request: {summary}"
                    )
                    if attempt < self.max_retries:
                        time.sleep(_retry_delay(attempt, exc.headers.get("Retry-After")))
                        continue
                    raise last_error from exc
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
                time.sleep(_retry_delay(attempt, None))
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


_JSON_REQUEST = re.compile(
    r"return (?:one|a) json object|json object only|one json object and nothing else",
    re.IGNORECASE,
)


def parse_json_object(text: str) -> dict[str, Any] | None:
    """Extract the first JSON object from a model response, if any."""

    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```(?:json)?\s*", "", stripped)
        stripped = re.sub(r"\s*```$", "", stripped)
    decoder = json.JSONDecoder()
    for index, char in enumerate(stripped):
        if char != "{":
            continue
        try:
            value, _ = decoder.raw_decode(stripped[index:])
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            return value
    return None


def _is_json_object(text: str) -> bool:
    parsed = parse_json_object(text)
    return bool(parsed)


def _invoke_once(llm: Any, system: str, user: str, temperature: float, max_tokens: int) -> str:
    if isinstance(llm, _HttpQwenChat):
        response = llm.invoke(
            [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            temperature=temperature,
            max_tokens=max_tokens,
        )
    else:
        from langchain_core.messages import HumanMessage, SystemMessage

        runnable = llm
        bind = getattr(llm, "bind", None)
        if callable(bind):
            try:
                runnable = bind(temperature=temperature, max_tokens=max_tokens)
            except Exception:
                runnable = llm
        response = runnable.invoke([SystemMessage(content=system), HumanMessage(content=user)])
    content = getattr(response, "content", response)
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and isinstance(item.get("text"), str):
                parts.append(item["text"])
        content = "".join(parts)
    return str(content).strip()


def invoke_text(
    llm: Any | None,
    system: str,
    user: str,
    *,
    temperature: float | None = None,
    max_tokens: int | None = None,
) -> str:
    """Invoke the chat model and return plain text.

    Structured (JSON) prompts get a lower temperature, a larger token
    budget, and exactly one repair retry when the reply is not a valid
    JSON object. Free-text prompts are returned untouched.
    """

    if llm is None:
        raise StudyModelUnavailable(
            "The Study Assistant model is not configured. Add the existing provider key to the backend .env."
        )
    structured = bool(_JSON_REQUEST.search(user)) and "no json" not in user.casefold()
    if temperature is None:
        temperature = 0.1 if structured else 0.3
    if max_tokens is None:
        max_tokens = 6000 if structured else 4096
    text = _invoke_once(llm, system, user, temperature, max_tokens)
    if structured and text and not _is_json_object(text):
        repair = (
            f"{user}\n\nYour previous reply was not a valid JSON object:\n"
            f"{text[:6000]}\n\nReply again with ONE valid JSON object only, "
            "matching the requested shape exactly. No Markdown fence, no prose."
        )
        repaired = _invoke_once(llm, system, repair, 0.0, max_tokens)
        if _is_json_object(repaired):
            text = repaired
        # Otherwise keep the original: tutor Markdown fallback still works,
        # and quiz/exam report their existing structured error.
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
