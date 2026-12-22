"""Shared Qwen chat-model factory for every Study Agent capability.

Only the configured model is used. There is no automatic fallback to another
provider; when the provider is unavailable callers receive a clear error.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from .config import QWEN_BASE_URL, QWEN_MODEL, api_key, ensure_vendor_path


class StudyModelUnavailable(RuntimeError):
    """Raised when the configured Qwen model cannot be used."""


@lru_cache(maxsize=1)
def get_study_llm() -> Any:
    ensure_vendor_path()
    key = api_key()
    if not key:
        raise StudyModelUnavailable(
            "The existing API key for api.apinex.bond is not configured in the backend environment."
        )
    try:
        from langchain_openai import ChatOpenAI
    except Exception as exc:  # pragma: no cover - depends on local vendor bundle
        raise StudyModelUnavailable(
            "The LangChain OpenAI-compatible client is not available in backend/rag_vendor."
        ) from exc
    return ChatOpenAI(
        model=QWEN_MODEL,
        api_key=key,
        base_url=QWEN_BASE_URL,
        temperature=0.2,
        timeout=90,
        max_retries=2,
    )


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
