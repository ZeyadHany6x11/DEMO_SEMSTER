"""Configurable web-search provider used by the course-search agent.

Only real responses from the configured provider are returned. When no provider
key is configured we return an explicit error instead of inventing results.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any

from ..config import redact


class WebSearchError(RuntimeError):
    pass


def configured_provider() -> str | None:
    if os.environ.get("TAVILY_API_KEY"):
        return "tavily"
    if os.environ.get("EXA_API_KEY"):
        return "exa"
    return None


def is_configured() -> bool:
    return configured_provider() is not None


def _post_json(url: str, payload: dict[str, Any], headers: dict[str, str], timeout: float = 25.0) -> dict[str, Any]:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Accept": "application/json", **headers},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 - fixed provider URL
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise WebSearchError(f"The web search provider returned HTTP {exc.code}.") from exc
    except urllib.error.URLError as exc:
        raise WebSearchError(f"The web search provider could not be reached: {redact(str(exc.reason))}") from exc
    except (TimeoutError, json.JSONDecodeError) as exc:
        raise WebSearchError("The web search provider returned an unreadable response.") from exc


def search_web(query: str, limit: int = 5) -> list[dict[str, str]]:
    provider = configured_provider()
    if provider is None:
        raise WebSearchError(
            "Web search is not configured. Add TAVILY_API_KEY or EXA_API_KEY to the backend environment to find real courses."
        )
    if provider == "tavily":
        key = os.environ["TAVILY_API_KEY"].strip()
        data = _post_json(
            "https://api.tavily.com/search",
            {"api_key": key, "query": query, "max_results": limit, "search_depth": "basic", "include_answer": False},
            {},
        )
        results = []
        for item in data.get("results", []):
            url = str(item.get("url") or "").strip()
            title = str(item.get("title") or "").strip()
            if not url or not title:
                continue
            results.append({"title": title, "url": url, "snippet": str(item.get("content") or "").strip(), "provider": "tavily"})
        return results[:limit]

    key = os.environ["EXA_API_KEY"].strip()
    data = _post_json(
        "https://api.exa.ai/search",
        {"query": query, "numResults": limit, "type": "auto", "contents": {"text": {"maxCharacters": 600}}},
        {"x-api-key": key},
    )
    results = []
    for item in data.get("results", []):
        url = str(item.get("url") or "").strip()
        title = str(item.get("title") or "").strip()
        if not url or not title:
            continue
        snippet = item.get("text") or item.get("summary") or ""
        results.append({"title": title, "url": url, "snippet": str(snippet).strip()[:600], "provider": "exa"})
    return results[:limit]
