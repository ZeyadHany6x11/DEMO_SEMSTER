"""Educational web search used by the course-search agent.

The logic here is deliberately plain Python: build a small search plan from
what the student actually asked for, over-fetch real results from whichever
provider is configured (Tavily, then Exa, then keyless DuckDuckGo), then
filter, deduplicate and rank them deterministically. YouTube is prioritised
for courses unless the student names a platform ("on Coursera", "على
كورسيرا", "site:example.edu"), in which case only that platform is searched.
No course, URL or result is ever fabricated.
"""

from __future__ import annotations

import html
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any

from ..config import redact

USER_AGENT = "SEMSTERStudyAssistant/1.0 (educational search; mailto:study@example.org)"

Result = dict[str, Any]


class WebSearchError(RuntimeError):
    pass


# ---------------------------------------------------------------------------
# Platform registry (configuration, not a list of courses)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Platform:
    id: str
    label_en: str
    label_ar: str
    domains: tuple[str, ...]
    aliases: tuple[str, ...]


PLATFORMS: tuple[Platform, ...] = (
    Platform("youtube", "YouTube", "يوتيوب", ("youtube.com", "youtu.be"),
             ("youtube", "you tube", "yt", "يوتيوب", "اليوتيوب")),
    Platform("coursera", "Coursera", "كورسيرا", ("coursera.org",),
             ("coursera", "كورسيرا", "كورسيرة")),
    Platform("udemy", "Udemy", "يوديمي", ("udemy.com",),
             ("udemy", "يوديمي", "يودمي")),
    Platform("edx", "edX", "إدكس", ("edx.org",),
             ("edx", "ed x", "إدكس", "ادكس")),
    Platform("khan_academy", "Khan Academy", "أكاديمية خان", ("khanacademy.org",),
             ("khan academy", "khanacademy", "أكاديمية خان", "اكاديمية خان")),
    Platform("udacity", "Udacity", "يوداسيتي", ("udacity.com",),
             ("udacity", "يوداسيتي")),
    Platform("skillshare", "Skillshare", "سكيل شير", ("skillshare.com",),
             ("skillshare", "سكيل شير", "سكيلشير")),
    Platform("linkedin_learning", "LinkedIn Learning", "لينكدإن ليرنينج",
             ("linkedin.com",), ("linkedin learning", "linkedin", "لينكدإن", "لينكدان")),
    Platform("mit_ocw", "MIT OpenCourseWare", "MIT OCW", ("ocw.mit.edu",),
             ("mit ocw", "mit opencourseware", "opencourseware")),
    Platform("freecodecamp", "freeCodeCamp", "freeCodeCamp", ("freecodecamp.org",),
             ("freecodecamp", "free code camp")),
)

_PLATFORM_BY_ID = {platform.id: platform for platform in PLATFORMS}
YOUTUBE_DOMAINS = _PLATFORM_BY_ID["youtube"].domains
TRUSTED_DOMAINS = tuple(
    domain for platform in PLATFORMS if platform.id != "youtube" for domain in platform.domains
)
# Social / coupon / piracy noise that should never be a course recommendation.
JUNK_DOMAINS = (
    "pinterest.com", "quora.com", "facebook.com", "instagram.com", "tiktok.com",
    "twitter.com", "x.com", "reddit.com", "coupon", "torrent", "crack",
    "pdfdrive", "oceanofpdf", "courseupload", "udemyfreebies", "freecoursesite",
)


def _host(url: str) -> str:
    return (urllib.parse.urlparse(url).hostname or "").lower().removeprefix("www.")


def _domain_matches(host: str, domains: tuple[str, ...] | list[str]) -> bool:
    return any(host == domain or host.endswith("." + domain) for domain in domains)


def platform_for_url(url: str) -> Platform | None:
    host = _host(url)
    for platform in PLATFORMS:
        if _domain_matches(host, platform.domains):
            return platform
    return None


# ---------------------------------------------------------------------------
# Search plan: what the student asked for, parsed deterministically
# ---------------------------------------------------------------------------


@dataclass
class SearchPlan:
    topic: str
    platforms: tuple[Platform, ...] = ()          # explicitly requested, if any
    exclude_platforms: tuple[Platform, ...] = ()
    language: str = "en"                          # "ar" or "en"
    free_only: bool = False
    level: str | None = None                      # beginner/intermediate/advanced

    @property
    def explicit(self) -> bool:
        return bool(self.platforms)

    def as_dict(self) -> dict[str, Any]:
        return {
            "topic": self.topic,
            "platforms": [platform.id for platform in self.platforms],
            "exclude_platforms": [platform.id for platform in self.exclude_platforms],
            "language": self.language,
            "free_only": self.free_only,
            "level": self.level,
        }


_ARABIC_RE = re.compile(r"[\u0600-\u06FF]")
_NEGATION_RE = re.compile(
    r"\b(not|no|without|except|avoid|never)\b|مش|بدون|غير|ما عدا|بلاش|لا أريد|لا اريد|مش عايز",
    re.IGNORECASE,
)
_DOMAIN_RE = re.compile(
    r"(?:site:|on\s+|from\s+|at\s+|على\s+|من\s+|في\s+)"
    r"((?:[a-z0-9-]+\.)+(?:com|org|net|edu|io|co|me|tv|academy|school|learn))",
    re.IGNORECASE,
)
_LEVELS = (
    ("beginner", re.compile(r"\b(beginner|beginners|from scratch|basics?)\b|للمبتدئين|مبتدئ|من الصفر|أساسيات|اساسيات", re.I)),
    ("intermediate", re.compile(r"\bintermediate\b|متوسط", re.I)),
    ("advanced", re.compile(r"\b(advanced|expert)\b|متقدم|احترافي", re.I)),
)
_FREE_RE = re.compile(r"\bfree\b|مجاني|مجانية|بالمجان", re.IGNORECASE)
_GENERIC_TOPIC_RE = re.compile(
    r"^(this|that|the same|same|it|this topic|that topic|the topic|الموضوع ده|الموضوع دا|"
    r"نفس الموضوع|هذا الموضوع|الموضوع|ده|دا|هذا|ذلك)$",
    re.IGNORECASE,
)


def _alias_pattern(alias: str) -> re.Pattern[str]:
    escaped = re.escape(alias)
    if alias.isascii():
        return re.compile(rf"(?<![\w]){escaped}(?![\w])", re.IGNORECASE)
    return re.compile(escaped)


def _find_platforms(message: str) -> tuple[list[Platform], list[Platform], list[tuple[int, int]]]:
    """Return (requested, excluded, matched spans) for platform mentions."""

    requested: list[Platform] = []
    excluded: list[Platform] = []
    spans: list[tuple[int, int]] = []
    mentions: list[tuple[int, Platform, tuple[int, int]]] = []

    for platform in PLATFORMS:
        for alias in platform.aliases:
            for match in _alias_pattern(alias).finditer(message):
                mentions.append((match.start(), platform, match.span()))
    for match in _DOMAIN_RE.finditer(message):
        domain = match.group(1).lower().removeprefix("www.")
        known = next((p for p in PLATFORMS if _domain_matches(domain, p.domains)), None)
        platform = known or Platform(domain, domain, domain, (domain,), (domain,))
        mentions.append((match.start(1), platform, match.span(1)))

    for start, platform, span in sorted(mentions):
        spans.append(span)
        before = message[max(0, start - 28):start]
        target = excluded if _NEGATION_RE.search(before) else requested
        if platform.id not in {item.id for item in target}:
            target.append(platform)
    # A platform both requested and excluded ("YouTube, not Coursera" is fine;
    # "not YouTube ... on YouTube" is contradictory) — exclusion wins only if
    # it was never positively requested after it; simplest: request wins.
    excluded = [p for p in excluded if p.id not in {item.id for item in requested}]
    return requested, excluded, spans


_FILLER_PHRASES = [
    # command / request filler, English then Arabic (longest first matters)
    r"can you|could you|please|i want|i need|i'm looking for|i am looking for|looking for",
    r"find me|find|search for|search|look for|show me|give me|get me|recommend|suggest|bring me",
    r"similar to|related to|similar|related|online",
    r"ابحث لي عن|ابحث عن|ابحث|دور لي على|دور على|دور|هات لي|هات|عايز|عاوز|أريد|اريد|محتاج|ممكن|لو سمحت",
    r"مشابهة|مشابه|متعلقة|مرتبطة",
]
_COURSE_NOUNS = (
    r"\b(courses?|tutorials?|videos|lessons?|playlists?|resources?|materials?|lectures?)\b"
    r"|دورات|دورة|كورسات|كورس|فيديوهات|محاضرات|مصادر|شروحات|شرح"
)


def clean_topic(message: str, spans: list[tuple[int, int]] | None = None) -> str:
    """Strip command/platform filler, leaving just the subject to search for."""

    text = re.sub(r"https?://\S+", " ", message or "")
    if spans:
        # Platform aliases can overlap ("على اليوتيوب" + "اليوتيوب"); merge
        # before cutting or the second cut eats into the topic itself.
        merged: list[list[int]] = []
        for start, end in sorted(spans):
            if merged and start <= merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], end)
            else:
                merged.append([start, end])
        for start, end in reversed(merged):
            text = text[:start] + " " + text[end:]
    text = _DOMAIN_RE.sub(" ", text)
    for phrase in _FILLER_PHRASES:
        # Whole words only: "دور" must not eat the start of "دورات".
        text = re.sub(rf"(?<!\w)(?:{phrase})(?!\w)", " ", text, flags=re.IGNORECASE)
    text = re.sub(rf"(?<!\w)(?:{_COURSE_NOUNS})(?!\w)", " ", text, flags=re.IGNORECASE)
    text = _FREE_RE.sub(" ", text)
    for _level, pattern in _LEVELS:
        text = pattern.sub(" ", text)
    # Leading/trailing connector words only; keep connectors inside a topic
    # ("الذكاء الاصطناعي في الطب" must stay intact).
    for _ in range(4):
        stripped = re.sub(
            r"^\s*(a|an|the|about|on|for|to learn|learn|learning|study|studying|"
            r"explain|explaining|عن|في|على|من|لتعلم|اتعلم|تعلم|أتعلم)\b\s*",
            " ", text, flags=re.IGNORECASE)
        if stripped == text:
            break
        text = stripped
    text = re.sub(r"\s*\b(about|on|for|please|عن|في|على|من)\s*$", " ", text, flags=re.IGNORECASE)
    text = " ".join(re.sub(r"[^\w\s\u0600-\u06FF+#.-]", " ", text).split()).strip(" .-")
    # "that explains this topic more deeply" names no subject: drop the
    # generic reference and keep only any real subject words around it.
    if re.search(r"\b(this|that|the same|same) topic\b|الموضوع (ده|دا)|نفس الموضوع|هذا الموضوع",
                 text, re.IGNORECASE):
        text = re.sub(r"\b(this|that|the same|same) topic\b|الموضوع (ده|دا)|نفس الموضوع|هذا الموضوع",
                      " ", text, flags=re.IGNORECASE)
        text = re.sub(r"\b(that|this|explain|explains|explaining|more|deeply|better|"
                      r"أكتر|اكتر|بعمق)\b", " ", text, flags=re.IGNORECASE)
        text = " ".join(text.split()).strip(" .-")
    if len(text) > 120:
        text = text[:120].rsplit(" ", 1)[0]
    return "" if _GENERIC_TOPIC_RE.match(text) else text


def build_search_plan(message: str, section_titles: list[str] | None = None) -> SearchPlan:
    """Parse a student request into a plan. Never uses raw file content."""

    text = " ".join(str(message or "").split())
    requested, excluded, spans = _find_platforms(text)
    topic = clean_topic(text, spans)
    if not topic:
        # Generic request ("find similar courses"): the retrieved section
        # titles are the subject — titles only, never file content or names.
        titles = [clean_topic(title) for title in (section_titles or [])]
        topic = " ".join(title for title in titles if title)[:120].strip()
    letters = [char for char in text if char.isalpha()]
    arabic = sum(1 for char in letters if _ARABIC_RE.match(char))
    language = "ar" if letters and arabic / len(letters) > 0.3 else "en"
    level = next((name for name, pattern in _LEVELS if pattern.search(text)), None)
    return SearchPlan(
        topic=topic,
        platforms=tuple(requested),
        exclude_platforms=tuple(excluded),
        language=language,
        free_only=bool(_FREE_RE.search(text)),
        level=level,
    )


@dataclass
class SearchQuery:
    query: str
    include_domains: tuple[str, ...] = ()
    exclude_domains: tuple[str, ...] = ()
    limit: int = 10
    purpose: str = ""


def plan_queries(plan: SearchPlan) -> list[SearchQuery]:
    """Over-fetch queries: explicit platform only, else YouTube + trusted sites."""

    extras = " ".join(part for part in (
        "free" if plan.free_only else "",
        plan.level or "",
    ) if part)
    excluded = tuple(domain for p in plan.exclude_platforms for domain in p.domains)
    arabic = plan.language == "ar"

    if plan.explicit:
        domains = tuple(domain for p in plan.platforms for domain in p.domains)
        if {p.id for p in plan.platforms} == {"youtube"}:
            suffix = "شرح كامل" if arabic else "full course playlist"
        else:
            suffix = "دورة شرح" if arabic else "course"
        return [SearchQuery(
            query=f"{plan.topic} {suffix} {extras}".strip(),
            include_domains=domains, exclude_domains=excluded, limit=12, purpose="platform",
        )]

    trusted = tuple(
        domain for domain in TRUSTED_DOMAINS if not _domain_matches(domain, excluded)
    )
    queries = []
    if not _domain_matches("youtube.com", excluded):
        queries.append(SearchQuery(
            query=f"{plan.topic} {'شرح كامل' if arabic else 'full course playlist'} {extras}".strip(),
            include_domains=YOUTUBE_DOMAINS, exclude_domains=excluded, limit=10, purpose="youtube",
        ))
    queries.append(SearchQuery(
        query=f"{plan.topic} {'دورة شرح' if arabic else 'course'} {extras}".strip(),
        include_domains=trusted, exclude_domains=excluded, limit=10, purpose="trusted",
    ))
    return queries


# ---------------------------------------------------------------------------
# Providers
# ---------------------------------------------------------------------------


def _api_key(name: str) -> str:
    return (os.environ.get(name) or "").strip()


def configured_provider() -> str:
    """The first provider that would be tried, else keyless."""

    if _api_key("TAVILY_API_KEY"):
        return "tavily"
    if _api_key("EXA_API_KEY"):
        return "exa"
    return "keyless"


def is_configured() -> bool:
    # Keyless DuckDuckGo is always available at runtime; failures are per request.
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


# --- keyless parsers -------------------------------------------------------

_TAG_RE = re.compile(r"<[^>]+>")
_ANCHOR_RE = re.compile(r"<a\b([^>]*)>(.*?)</a>", re.IGNORECASE | re.DOTALL)
_HREF_RE = re.compile(r"""href\s*=\s*['"]([^'"]+)['"]""", re.IGNORECASE)
_CLASS_RE = re.compile(r"""class\s*=\s*['"]([^'"]*)['"]""", re.IGNORECASE)
_SNIPPET_RE = re.compile(
    r"""<td\b[^>]*class\s*=\s*['"][^'"]*result-snippet[^'"]*['"][^>]*>(.*?)</td>""",
    re.IGNORECASE | re.DOTALL,
)


def _plain(fragment: str) -> str:
    return " ".join(html.unescape(_TAG_RE.sub(" ", fragment)).split())


_SNIPPET_BOILERPLATE = re.compile(
    r"^(channel|description|play all|what you'?ll learn|course content|"
    r"about this course|overview|image \d+ by [^•]+|playlist\s*•[^#]*|"
    r"\d[\d,]* views?|verified)\b[:•\s-]*",
    re.IGNORECASE,
)
_TIMESTAMP_CHAPTER = re.compile(r"#?\d+\s*\(\d{1,2}:\d{2}(?::\d{2})?\)\s*[^#⬇️]{0,60}")


def clean_snippet(snippet: str, title: str = "", limit: int = 220) -> str:
    """Turn raw provider scrape text into a readable one-line summary.

    Tavily content often arrives as page markdown ("# Title ## Channel: X
    ### Description ..."), which reads terribly in the listing. Strip the
    markdown/boilerplate, drop a leading repeat of the title, remove chapter
    timestamp lists, and truncate on a word boundary.
    """

    text = html.unescape(str(snippet or ""))
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", text)          # images
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)       # links -> text
    text = re.sub(r"(?m)^\s{0,3}#{1,6}\s*", " ", text)         # heading markers
    text = text.replace("#", " ").replace("**", " ").replace("__", " ")
    text = " ".join(text.split())
    # Drop a leading repeat of the result title (scrapes start with it).
    clean_title = " ".join(str(title or "").split()).strip(" -|")
    if clean_title and text.lower().startswith(clean_title.lower()):
        text = text[len(clean_title):].lstrip(" -|•:").strip()
    for _ in range(4):  # boilerplate can stack: "Channel: X Description ..."
        stripped = _SNIPPET_BOILERPLATE.sub("", text, count=1).strip()
        if stripped == text:
            break
        text = stripped
    text = _TIMESTAMP_CHAPTER.sub(" ", text)
    text = re.sub(r"\.{3,}more\b", " ", text, flags=re.IGNORECASE)
    text = " ".join(text.split()).strip(" -|•")
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0].rstrip(" ,;:-")
    return f"{cut}…" if cut else ""


def decode_ddg_url(href: str) -> str:
    """Resolve DuckDuckGo redirect links to their real destination URL."""

    raw = html.unescape(href.strip())
    if raw.startswith("//"):
        raw = f"https:{raw}"
    parsed = urllib.parse.urlparse(raw)
    if "duckduckgo.com" in parsed.netloc and parsed.path.startswith("/l/"):
        target = (urllib.parse.parse_qs(parsed.query).get("uddg") or [""])[0]
        if target:
            raw = urllib.parse.unquote(target)
    return raw


def parse_ddg_lite(html_text: str, limit: int = 5) -> list[Result]:
    """Extract result links and snippets from a DuckDuckGo Lite results page."""

    snippets = [_plain(match.group(1)) for match in _SNIPPET_RE.finditer(html_text)]
    results: list[Result] = []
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
        title = _plain(label)
        if not url.startswith(("http://", "https://")) or not title:
            continue
        results.append({"title": title, "url": url, "snippet": snippet[:600],
                        "provider": "duckduckgo"})
        if len(results) >= limit:
            break
    return results


def parse_wikipedia(payload: Any) -> list[Result]:
    if not isinstance(payload, dict) or not isinstance(payload.get("query"), dict):
        return []
    items = payload["query"].get("search")
    if not isinstance(items, list):
        return []
    results: list[Result] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "").strip()
        if not title:
            continue
        slug = urllib.parse.quote(title.replace(" ", "_"), safe="()_,-")
        results.append({"title": title, "url": f"https://en.wikipedia.org/wiki/{slug}",
                        "snippet": _plain(str(item.get("snippet") or ""))[:600],
                        "provider": "wikipedia"})
    return results


def parse_openalex(payload: Any) -> list[Result]:
    if not isinstance(payload, dict) or not isinstance(payload.get("results"), list):
        return []
    results: list[Result] = []
    for item in payload["results"]:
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
        url = url or str(item.get("doi") or "")
        if not url.startswith(("http://", "https://")):
            continue
        venue = ""
        if isinstance(primary, dict) and isinstance(primary.get("source"), dict):
            venue = str(primary["source"].get("display_name") or "")
        year = item.get("publication_year")
        meta = " · ".join(part for part in (str(year) if year else "", venue) if part)
        results.append({"title": title, "url": url, "snippet": meta[:300],
                        "provider": "openalex"})
    return results


def search_ddg_lite(query: str, limit: int = 5,
                    include_domains: tuple[str, ...] = (),
                    exclude_domains: tuple[str, ...] = ()) -> list[Result]:
    scoped = query
    if len(include_domains) == 1:
        scoped += f" site:{include_domains[0]}"
    elif include_domains:
        scoped += " (" + " OR ".join(f"site:{domain}" for domain in include_domains) + ")"
    scoped += "".join(f" -site:{domain}" for domain in exclude_domains)
    url = "https://lite.duckduckgo.com/lite/?" + urllib.parse.urlencode({"q": scoped})
    return parse_ddg_lite(_request_text(url), limit=limit)


def search_wikipedia(query: str, limit: int = 3) -> list[Result]:
    url = "https://en.wikipedia.org/w/api.php?" + urllib.parse.urlencode({
        "action": "query", "list": "search", "srsearch": query,
        "format": "json", "srlimit": str(max(1, min(limit, 8))),
    })
    return parse_wikipedia(_request_json(url))[:limit]


def search_openalex(query: str, limit: int = 3) -> list[Result]:
    url = "https://api.openalex.org/works?" + urllib.parse.urlencode({
        "search": query, "per-page": str(max(1, min(limit, 8))),
        "select": "display_name,doi,primary_location,publication_year",
    })
    return parse_openalex(_request_json(url))[:limit]


def _search_keyless(query: str, limit: int,
                    include_domains: tuple[str, ...] = (),
                    exclude_domains: tuple[str, ...] = (),
                    courses_only: bool = False) -> list[Result]:
    """DuckDuckGo, topped up with Wikipedia/OpenAlex for general searches.

    Course searches never get encyclopedia/paper results: those are exactly
    the "weird websites" students do not want as course recommendations.
    """

    errors: list[str] = []
    try:
        collected = search_ddg_lite(query, limit=limit,
                                    include_domains=include_domains,
                                    exclude_domains=exclude_domains)
    except WebSearchError as exc:
        collected, errors = [], [f"DuckDuckGo: {exc}"]

    if not courses_only and not include_domains and len(collected) < limit:
        for name, search in (("Wikipedia", search_wikipedia), ("OpenAlex", search_openalex)):
            if len(collected) >= limit:
                break
            try:
                collected.extend(search(query, limit=limit - len(collected)))
            except WebSearchError as exc:
                errors.append(f"{name}: {exc}")

    merged = _dedupe(collected, limit)
    if not merged and errors:
        raise WebSearchError("Educational web search is unavailable right now. " + " ".join(errors))
    return merged


def _search_tavily(query: str, limit: int,
                   include_domains: tuple[str, ...] = (),
                   exclude_domains: tuple[str, ...] = (),
                   depth: str = "basic") -> list[Result]:
    key = _api_key("TAVILY_API_KEY")
    payload: dict[str, Any] = {
        "query": query, "max_results": limit,
        "search_depth": depth, "include_answer": False,
    }
    if include_domains:
        payload["include_domains"] = list(include_domains)
    if exclude_domains:
        payload["exclude_domains"] = list(exclude_domains)
    data = _post_json("https://api.tavily.com/search", payload,
                      {"Authorization": f"Bearer {key}"})
    results = []
    for item in data.get("results", []) if isinstance(data, dict) else []:
        if not isinstance(item, dict):
            continue
        url, title = str(item.get("url") or "").strip(), str(item.get("title") or "").strip()
        if not url or not title:
            continue
        score = item.get("score")
        results.append({
            "title": title, "url": url,
            "snippet": str(item.get("content") or "").strip()[:600],
            "provider": "tavily",
            "score": float(score) if isinstance(score, (int, float)) else None,
        })
    return results[:limit]


def _search_exa(query: str, limit: int,
                include_domains: tuple[str, ...] = (),
                exclude_domains: tuple[str, ...] = ()) -> list[Result]:
    key = _api_key("EXA_API_KEY")
    payload: dict[str, Any] = {
        "query": query, "numResults": limit, "type": "auto",
        "contents": {"text": {"maxCharacters": 600}},
    }
    if include_domains:
        payload["includeDomains"] = list(include_domains)
    if exclude_domains:
        payload["excludeDomains"] = list(exclude_domains)
    data = _post_json("https://api.exa.ai/search", payload, {"x-api-key": key})
    results = []
    for item in data.get("results", []) if isinstance(data, dict) else []:
        if not isinstance(item, dict):
            continue
        url, title = str(item.get("url") or "").strip(), str(item.get("title") or "").strip()
        if not url or not title:
            continue
        score = item.get("score")
        results.append({
            "title": title, "url": url,
            "snippet": str(item.get("text") or item.get("summary") or "").strip()[:600],
            "provider": "exa",
            "score": float(score) if isinstance(score, (int, float)) else None,
        })
    return results[:limit]


def search_web(query: str, limit: int = 5,
               include_domains: tuple[str, ...] = (),
               exclude_domains: tuple[str, ...] = (),
               courses_only: bool = False, depth: str = "basic") -> list[Result]:
    """Search with a fallback chain: Tavily -> Exa -> keyless.

    A keyed provider failing or returning nothing no longer kills the search;
    the next provider is tried, and only total failure raises.
    """

    cleaned = " ".join(str(query).split())[:400]
    if not cleaned:
        raise WebSearchError("Enter a topic to search for.")
    first = configured_provider()
    chain = [first]
    if first == "tavily" and _api_key("EXA_API_KEY"):
        chain.append("exa")
    if first != "keyless":
        chain.append("keyless")

    errors: list[str] = []
    for provider in chain:
        try:
            if provider == "tavily":
                results = _search_tavily(cleaned, limit, include_domains, exclude_domains, depth)
            elif provider == "exa":
                results = _search_exa(cleaned, limit, include_domains, exclude_domains)
            else:
                results = _search_keyless(cleaned, limit, include_domains,
                                          exclude_domains, courses_only)
        except WebSearchError as exc:
            errors.append(f"{provider}: {exc}")
            continue
        if results:
            return results
    if errors:
        raise WebSearchError("Educational web search is unavailable right now. " + " ".join(errors))
    return []


# ---------------------------------------------------------------------------
# Canonicalisation, filtering and ranking (all deterministic Python)
# ---------------------------------------------------------------------------

_TRACKING_PARAMS = {"si", "feature", "fbclid", "gclid", "ref", "ref_src", "igshid", "mc_cid", "mc_eid"}


def canonical_url(url: str) -> str | None:
    """A stable URL for dedupe/display, or None if it is not a real web URL."""

    parsed = urllib.parse.urlparse(str(url or "").strip())
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in ("http", "https") or "." not in host or parsed.username:
        return None
    path = parsed.path.rstrip("/") or "/"
    query = urllib.parse.parse_qs(parsed.query)

    if host in ("youtu.be", "www.youtu.be"):
        video_id = path.strip("/").split("/")[0]
        if not video_id:
            return None
        params = {"v": video_id}
        if query.get("list"):
            params["list"] = query["list"][0]
        return "https://www.youtube.com/watch?" + urllib.parse.urlencode(params)
    if _domain_matches(host, YOUTUBE_DOMAINS):
        keep = {key: query[key][0] for key in ("v", "list") if query.get(key)}
        base = f"https://www.youtube.com{path}"
        return base + ("?" + urllib.parse.urlencode(keep) if keep else "")

    kept = [(key, value) for key, values in query.items()
            if not key.startswith("utm_") and key not in _TRACKING_PARAMS
            for value in values[:1]]
    base = f"{parsed.scheme}://{host.removeprefix('www.')}{path}"
    return base + ("?" + urllib.parse.urlencode(kept) if kept else "")


def _kind(url: str, platform: Platform | None) -> str:
    path = urllib.parse.urlparse(url).path.lower()
    if platform and platform.id == "youtube":
        if "/playlist" in path or "list=" in url:
            return "playlist"
        if "/shorts/" in path:
            return "short"
        if "/watch" in path:
            return "video"
        if path.startswith(("/@", "/channel", "/c/", "/user")):
            return "channel"
        return "video"
    if re.search(r"/(learn|course|courses|specializations?|programs?|nanodegree|classes?)/", path + "/"):
        return "course"
    if "/wiki/" in path:
        return "article"
    return "course" if platform else "page"


_STOPWORDS = {
    "the", "a", "an", "and", "or", "of", "to", "in", "for", "on", "with", "course",
    "tutorial", "full", "complete", "learn", "في", "من", "على", "عن", "إلى", "الى",
}


def _tokens(text: str) -> set[str]:
    return {token for token in re.findall(r"[\w\u0600-\u06FF]+", text.lower())
            if len(token) > 2 and token not in _STOPWORDS}


def _is_junk(result: Result, url: str) -> bool:
    host, path = _host(url), urllib.parse.urlparse(url).path.lower()
    title = str(result.get("title") or "").lower()
    if any(junk in host for junk in JUNK_DOMAINS):
        return True
    if re.search(r"/(login|sign-?in|sign-?up|register|checkout|cart|search|results)(/|$)", path):
        return True
    return bool(re.search(r"\b(torrent|crack|keygen|pirated?)\b", f"{title} {path}"))


def _score(result: Result, plan: SearchPlan, position: int) -> float:
    url = result["url"]
    platform = platform_for_url(url)
    kind = result["kind"]
    title = str(result.get("title") or "")
    snippet = str(result.get("snippet") or "")
    text = f"{title} {snippet}".lower()

    provider_score = result.get("score")
    score = (float(provider_score) * 2.0 if isinstance(provider_score, (int, float))
             else max(0.0, 0.5 - position * 0.02))
    if plan.explicit:
        score += 3.0
    elif platform and platform.id == "youtube":
        score += 2.5
    elif platform:
        score += 1.5
    score += {"playlist": 1.2, "course": 1.0, "video": 0.6,
              "channel": -0.5, "short": -2.5, "article": -0.5}.get(kind, 0.0)

    topic_tokens = _tokens(plan.topic)
    if topic_tokens:
        score += 2.0 * len(topic_tokens & _tokens(title)) / len(topic_tokens)
        score += 0.5 * len(topic_tokens & _tokens(snippet)) / len(topic_tokens)

    arabic_text = bool(_ARABIC_RE.search(text))
    if plan.language == "ar" and arabic_text:
        score += 0.7
    elif plan.language == "en" and not arabic_text:
        score += 0.3
    if plan.free_only:
        if _FREE_RE.search(text) or (platform and platform.id == "youtube"):
            score += 0.8
        elif re.search(r"\$\s?\d|paid|premium", text):
            score -= 0.5
    if plan.level and _LEVELS and dict(_LEVELS)[plan.level].search(text):
        score += 0.5
    if re.search(r"\b(top|best)\s+\d+\b|list of .*courses", title, re.IGNORECASE):
        score -= 1.0
    if re.search(r"\b(live stream|livestream)\b|بث مباشر", text):
        score -= 1.5
    if re.search(r"\b(download|pdf)\b", title, re.IGNORECASE) and kind != "course":
        score -= 1.0
    return score


def _dedupe(results: list[Result], limit: int) -> list[Result]:
    seen: set[str] = set()
    merged: list[Result] = []
    for item in results:
        url = canonical_url(str(item.get("url") or "")) or str(item.get("url") or "")
        if not url or url.lower() in seen:
            continue
        seen.add(url.lower())
        merged.append(item)
        if len(merged) >= limit:
            break
    return merged


def rank_results(results: list[Result], plan: SearchPlan, limit: int = 5) -> list[Result]:
    """Filter, dedupe and rank raw provider results for the student's plan."""

    excluded_domains = tuple(d for p in plan.exclude_platforms for d in p.domains)
    explicit_domains = tuple(d for p in plan.platforms for d in p.domains)
    pool: list[Result] = []
    seen_urls: set[str] = set()
    for position, raw in enumerate(results):
        url = canonical_url(str(raw.get("url") or ""))
        title = " ".join(str(raw.get("title") or "").split())
        if not url or not title or url.lower() in seen_urls:
            continue
        host = _host(url)
        if _domain_matches(host, excluded_domains):
            continue
        if explicit_domains and not _domain_matches(host, explicit_domains):
            continue
        platform = platform_for_url(url)
        item = {
            "title": title,
            "url": url,
            "snippet": clean_snippet(str(raw.get("snippet") or ""), title, limit=600),
            "provider": str(raw.get("provider") or ""),
            "score": raw.get("score"),
            "platform": platform.id if platform else host,
            "platform_label": platform.label_en if platform else host,
            "kind": _kind(url, platform),
        }
        if _is_junk(item, url):
            continue
        # Unknown sites must at least look like a course on the topic;
        # trusted platforms and YouTube are kept on provider relevance.
        if not platform and not plan.explicit:
            overlap = _tokens(plan.topic) & _tokens(f"{title} {item['snippet']}")
            if not overlap and item["kind"] != "course":
                continue
        item["_rank"] = _score(item, plan, position)
        seen_urls.add(url.lower())
        pool.append(item)

    # Near-duplicate titles on the same domain (same course, two URLs).
    deduped: list[Result] = []
    for item in sorted(pool, key=lambda entry: entry["_rank"], reverse=True):
        tokens = _tokens(item["title"])
        duplicate = any(
            _host(item["url"]) == _host(kept["url"]) and tokens and _tokens(kept["title"])
            and len(tokens & _tokens(kept["title"])) / max(1, len(tokens | _tokens(kept["title"]))) > 0.85
            for kept in deduped
        )
        if not duplicate:
            deduped.append(item)

    if plan.explicit:
        selected = deduped[:limit]
    else:
        youtube = [item for item in deduped if item["platform"] == "youtube"]
        others = [item for item in deduped if item["platform"] != "youtube"]
        selected = youtube[:3]
        per_domain: dict[str, int] = {}
        for item in others:
            if len(selected) >= limit:
                break
            domain = _host(item["url"])
            if per_domain.get(domain, 0) >= 2:
                continue
            per_domain[domain] = per_domain.get(domain, 0) + 1
            selected.append(item)
        for item in youtube[3:]:  # fill any remaining slots, still YouTube-first order
            if len(selected) >= limit:
                break
            selected.append(item)

    for item in selected:
        item.pop("_rank", None)
        if item.get("score") is None:
            item.pop("score", None)
    return selected


def search_courses(plan: SearchPlan, limit: int = 5) -> tuple[list[Result], dict[str, Any]]:
    """Run the planned queries and return ranked results plus honest metadata."""

    queries = plan_queries(plan)
    raw: list[Result] = []
    errors: list[str] = []

    def run_query(search_query: SearchQuery) -> list[Result]:
        return search_web(
            search_query.query, limit=search_query.limit,
            include_domains=search_query.include_domains,
            exclude_domains=search_query.exclude_domains,
            courses_only=True,
        )

    if len(queries) > 1:
        with ThreadPoolExecutor(max_workers=len(queries)) as executor:
            futures = [executor.submit(run_query, query) for query in queries]
            for future in futures:
                try:
                    raw.extend(future.result())
                except WebSearchError as exc:
                    errors.append(str(exc))
    else:
        try:
            raw.extend(run_query(queries[0]))
        except WebSearchError as exc:
            errors.append(str(exc))

    ranked = rank_results(raw, plan, limit=limit)

    if len(ranked) < limit and not plan.explicit:
        # Open web only as a top-up, junk domains excluded, ranking still applied.
        open_query = SearchQuery(
            query=f"{plan.topic} {'دورة شرح' if plan.language == 'ar' else 'course tutorial'}",
            exclude_domains=tuple(d for d in JUNK_DOMAINS if "." in d) + tuple(
                d for p in plan.exclude_platforms for d in p.domains),
            limit=10, purpose="open",
        )
        queries.append(open_query)
        try:
            raw.extend(run_query(open_query))
            ranked = rank_results(raw, plan, limit=limit)
        except WebSearchError as exc:
            errors.append(str(exc))
    elif len(ranked) < 3 and plan.explicit and configured_provider() == "tavily":
        try:
            raw.extend(search_web(
                queries[0].query, limit=queries[0].limit,
                include_domains=queries[0].include_domains,
                exclude_domains=queries[0].exclude_domains,
                courses_only=True, depth="advanced",
            ))
            ranked = rank_results(raw, plan, limit=limit)
        except WebSearchError as exc:
            errors.append(str(exc))

    if not ranked and errors:
        raise WebSearchError(" ".join(errors))
    providers = list(dict.fromkeys(item["provider"] for item in ranked if item.get("provider")))
    metadata = {
        "plan": plan.as_dict(),
        "queries": [query.query for query in queries],
        "provider": providers[0] if providers else configured_provider(),
        "providers": providers,
    }
    return ranked, metadata
