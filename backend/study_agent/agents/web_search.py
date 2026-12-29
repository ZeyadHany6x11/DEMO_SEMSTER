"""Educational web search used by the course-search agent.

Returns only real results from configured providers. When Tavily/Exa keys are
present those are used; otherwise the keyless educational fallback queries
DuckDuckGo Lite, Wikipedia and OpenAlex and reports whatever those services
actually return. No result is fabricated, and when every provider fails the
error explains what happened.
"""

from __future__ import annotations

import html
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from ..config import redact

USER_AGENT = "SEMSTERStudyAssistant/1.0 (educational search; mailto:study@example.org)"


class WebSearchError(RuntimeError):
    pass


def configured_provider() -> str:
    """The active search provider: a keyed provider when configured, else keyless."""

    if os.environ.get("TAVILY_API_KEY"):
        return "tavily"
    if os.environ.get("EXA_API_KEY"):
        return "exa"
    return "keyless"


def is_configured() -> bool:
    # Keyless providers (DuckDuckGo Lite, Wikipedia, OpenAlex) are always available
    # at runtime; individual failures are reported per request.
    return True


def _request_text(url: str, headers: dict[str, str] | None = None, timeout: float = 20.0) -> str:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/json;q=0.9,*/*;q=0.8",
            "Accept-Language": "en,ar;q=0.8",
            **(headers or {}),
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 - fixed provider URLs
            return response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        raise WebSearchError(f"The web search provider returned HTTP {exc.code}.") from exc
    except urllib.error.URLError as exc:
        raise WebSearchError(f"The web search provider could not be reached: {redact(str(exc.reason))}") from exc
    except TimeoutError as exc:
        raise WebSearchError("The web search provider timed out.") from exc


def _request_json(url: str, timeout: float = 20.0) -> Any:
    text = _request_text(url, {"Accept": "application/json"}, timeout=timeout)
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise WebSearchError("The web search provider returned an unreadable response.") from exc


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


# ---------------------------------------------------------------------------
# Keyless providers
# ---------------------------------------------------------------------------

_TAG_RE = re.compile(r"<[^>]+>")
_ANCHOR_RE = re.compile(r"<a\b([^>]*)>(.*?)</a>", re.IGNORECASE | re.DOTALL)
_HREF_RE = re.compile(r"""href\s*=\s*['"]([^'"]+)['"]""", re.IGNORECASE)
_CLASS_RE = re.compile(r"""class\s*=\s*['"]([^'"]*)['"]""", re.IGNORECASE)
_SNIPPET_RE = re.compile(
    r"""<td\b[^>]*class\s*=\s*['"][^'"]*result-snippet[^'"]*['"][^>]*>(.*?)</td>""",
    re.IGNORECASE | re.DOTALL,
)


def _plain(fragment: str) -> str:
    text = _TAG_RE.sub(" ", fragment)
    text = html.unescape(text)
    return " ".join(text.split())


def decode_ddg_url(href: str) -> str:
    """Resolve DuckDuckGo redirect links to their real destination URL."""

    raw = html.unescape(href.strip())
    if raw.startswith("//"):
        raw = f"https:{raw}"
    parsed = urllib.parse.urlparse(raw)
    if "duckduckgo.com" in parsed.netloc and parsed.path.startswith("/l/"):
        query = urllib.parse.parse_qs(parsed.query)
        target = (query.get("uddg") or [""])[0]
        if target:
            raw = urllib.parse.unquote(target)
    return raw


def parse_ddg_lite(html_text: str, limit: int = 5) -> list[dict[str, str]]:
    """Extract result links and snippets from a DuckDuckGo Lite results page."""

    snippets = [_plain(match.group(1)) for match in _SNIPPET_RE.finditer(html_text)]
    results: list[dict[str, str]] = []
    snippet_index = 0
    for match in _ANCHOR_RE.finditer(html_text):
        attrs, label = match.group(1), match.group(2)
        class_match = _CLASS_RE.search(attrs)
        if not class_match or "result-link" not in class_match.group(1).split():
            continue
        href_match = _HREF_RE.search(attrs)
        snippet = snippets[snippet_index] if snippet_index < len(snippets) else ""
        snippet_index += 1
        if not href_match:
            continue
        url = decode_ddg_url(href_match.group(1))
        if not url.startswith(("http://", "https://")):
            continue
        title = _plain(label)
        if not title:
            continue
        results.append(
            {
                "title": title,
                "url": url,
                "snippet": snippet[:600],
                "provider": "duckduckgo",
            }
        )
        if len(results) >= limit:
            break
    return results


def parse_wikipedia(payload: Any) -> list[dict[str, str]]:
    if not isinstance(payload, dict):
        return []
    query = payload.get("query")
    if not isinstance(query, dict):
        return []
    items = query.get("search")
    if not isinstance(items, list):
        return []
    results: list[dict[str, str]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "").strip()
        if not title:
            continue
        slug = urllib.parse.quote(title.replace(" ", "_"), safe="()_,-")
        results.append(
            {
                "title": title,
                "url": f"https://en.wikipedia.org/wiki/{slug}",
                "snippet": _plain(str(item.get("snippet") or ""))[:600],
                "provider": "wikipedia",
            }
        )
    return results


def parse_openalex(payload: Any) -> list[dict[str, str]]:
    if not isinstance(payload, dict):
        return []
    items = payload.get("results")
    if not isinstance(items, list):
        return []
    results: list[dict[str, str]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        title = str(item.get("display_name") or item.get("title") or "").strip()
        if not title:
            continue
        url = ""
        primary = item.get("primary_location")
        if isinstance(primary, dict):
            url = str(primary.get("landing_page_url") or "")
            if not url and isinstance(primary.get("source"), dict):
                url = str(primary["source"].get("homepage_url") or "")
        if not url:
            url = str(item.get("doi") or "")
        if not url.startswith(("http://", "https://")):
            continue
        year = item.get("publication_year")
        venue = ""
        if isinstance(primary, dict) and isinstance(primary.get("source"), dict):
            venue = str(primary["source"].get("display_name") or "")
        meta = " · ".join(part for part in (str(year) if year else "", venue) if part)
        results.append(
            {
                "title": title,
                "url": url,
                "snippet": meta[:300],
                "provider": "openalex",
            }
        )
    return results


def search_ddg_lite(query: str, limit: int = 5) -> list[dict[str, str]]:
    url = "https://lite.duckduckgo.com/lite/?" + urllib.parse.urlencode({"q": query})
    return parse_ddg_lite(_request_text(url), limit=limit)


def search_wikipedia(query: str, limit: int = 3) -> list[dict[str, str]]:
    url = "https://en.wikipedia.org/w/api.php?" + urllib.parse.urlencode(
        {
            "action": "query",
            "list": "search",
            "srsearch": query,
            "format": "json",
            "srlimit": str(max(1, min(limit, 8))),
        }
    )
    return parse_wikipedia(_request_json(url))[:limit]


def search_openalex(query: str, limit: int = 3) -> list[dict[str, str]]:
    url = "https://api.openalex.org/works?" + urllib.parse.urlencode(
        {
            "search": query,
            "per-page": str(max(1, min(limit, 8))),
            "select": "display_name,doi,primary_location,publication_year",
        }
    )
    return parse_openalex(_request_json(url))[:limit]


def _dedupe(results: list[dict[str, str]], limit: int) -> list[dict[str, str]]:
    seen: set[str] = set()
    merged: list[dict[str, str]] = []
    for item in results:
        url = str(item.get("url") or "").strip()
        key = url.rstrip("/").lower()
        if not url or key in seen:
            continue
        seen.add(key)
        merged.append(item)
        if len(merged) >= limit:
            break
    return merged


def _search_keyless(query: str, limit: int) -> list[dict[str, str]]:
    collected: list[dict[str, str]] = []
    errors: list[str] = []

    try:
        collected.extend(search_ddg_lite(query, limit=limit))
    except WebSearchError as exc:
        errors.append(f"DuckDuckGo: {exc}")

    if len(collected) < limit:
        try:
            collected.extend(search_wikipedia(query, limit=limit - len(collected)))
        except WebSearchError as exc:
            errors.append(f"Wikipedia: {exc}")

    if len(collected) < limit:
        try:
            openalex_items = search_openalex(query, limit=limit - len(collected))
            collected.extend(openalex_items)
        except WebSearchError as exc:
            errors.append(f"OpenAlex: {exc}")

    merged = _dedupe(collected, limit)
    if not merged and errors:
        raise WebSearchError("Educational web search is unavailable right now. " + " ".join(errors))
    return merged


def search_web(query: str, limit: int = 5) -> list[dict[str, str]]:
    cleaned = " ".join(str(query).split())[:400]
    if not cleaned:
        raise WebSearchError("Enter a topic to search for.")
    provider = configured_provider()
    if provider == "tavily":
        return _search_tavily(cleaned, limit)
    if provider == "exa":
        return _search_exa(cleaned, limit)
    return _search_keyless(cleaned, limit)


def _search_tavily(query: str, limit: int) -> list[dict[str, str]]:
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
        results.append(
            {
                "title": title,
                "url": url,
                "snippet": str(item.get("content") or "").strip(),
                "provider": "tavily",
            }
        )
    return results[:limit]


def _search_exa(query: str, limit: int) -> list[dict[str, str]]:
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
        results.append(
            {
                "title": title,
                "url": url,
                "snippet": str(snippet).strip()[:600],
                "provider": "exa",
            }
        )
    return results[:limit]
