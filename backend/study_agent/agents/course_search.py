"""Course-search agent: verified external course recommendations.

Python does the planning, searching, ranking and final listing. The model is
only allowed to add a one-line "why this fits" note per numbered result; it
never chooses courses or writes URLs, and any note containing a link is
discarded, so the student only ever sees verified result URLs.
"""

from __future__ import annotations

import json
import re

from .. import retrieval
from ..prompts import render_prompt
from . import web_search
from .base import AgentContext, AgentOutput, AgentUnavailable, call_model, parse_json_object

AGENT_ID = "course_search"

_KIND_LABELS = {
    "en": {"playlist": "Playlist", "video": "Video", "course": "Course",
           "channel": "Channel", "short": "Short", "article": "Article", "page": "Resource"},
    "ar": {"playlist": "قائمة تشغيل", "video": "فيديو", "course": "دورة",
           "channel": "قناة", "short": "فيديو قصير", "article": "مقال", "page": "مصدر"},
}
_PLATFORM_AR = {platform.id: platform.label_ar for platform in web_search.PLATFORMS}


def _escape_markdown(text: str) -> str:
    return re.sub(r"([\\\[\]()])", r"\\\1", text)


def _platform_label(result: dict, language: str) -> str:
    if language == "ar":
        return _PLATFORM_AR.get(str(result.get("platform")), str(result.get("platform_label") or ""))
    return str(result.get("platform_label") or result.get("platform") or "")


def format_listing(results: list[dict], plan: web_search.SearchPlan,
                   notes: dict[int, str] | None = None) -> str:
    """Deterministic grouped listing in the student's language."""

    arabic = plan.language == "ar"
    notes = notes or {}
    if plan.explicit:
        names = " / ".join(_platform_label({"platform": p.id, "platform_label": p.label_en},
                                           plan.language) for p in plan.platforms)
        heading = (f"🔎 **أفضل نتائج على {names} عن {plan.topic}**"
                   if arabic else f"🔎 **Best results on {names} for {plan.topic}**")
        groups: list[tuple[str, list[tuple[int, dict]]]] = [
            ("", list(enumerate(results, start=1)))]
    else:
        heading = (f"🔎 **أفضل كورسات وفيديوهات شرح عن {plan.topic}** — يوتيوب الأول"
                   if arabic else
                   f"🔎 **Best courses and tutorials for {plan.topic}** — YouTube first")
        indexed = list(enumerate(results, start=1))
        youtube = [(i, r) for i, r in indexed if r.get("platform") == "youtube"]
        others = [(i, r) for i, r in indexed if r.get("platform") != "youtube"]
        groups = [
            ("▶️ يوتيوب" if arabic else "▶️ YouTube", youtube),
            ("🎓 منصات تعليمية" if arabic else "🎓 Learning platforms", others),
        ]

    kind_icons = {"playlist": "📺", "video": "🎬", "course": "🎓",
                  "channel": "📡", "short": "⚡", "article": "📄", "page": "🔗"}
    lines = [heading, ""]
    for group_label, items in groups:
        if not items:
            continue
        if group_label:
            lines.extend([f"### {group_label}", ""])
        for index, item in items:
            kind = _KIND_LABELS[plan.language].get(str(item.get("kind")), "")
            icon = kind_icons.get(str(item.get("kind")), "🔗")
            meta = " · ".join(part for part in (
                _platform_label(item, plan.language), kind) if part)
            title = _escape_markdown(" ".join(str(item["title"]).split()))
            lines.append(f"{index}. {icon} **[{title}]({item['url']})**")
            if meta:
                lines.append(f"   *{meta}*")
            note = str(notes.get(index) or "").strip()
            snippet = web_search.clean_snippet(
                str(item.get("snippet") or ""), str(item.get("title") or ""), limit=180)
            # The model's one-liner and the snippet say the same thing;
            # show the cleaner one, never both walls of text.
            if snippet and not note:
                lines.append(f"   {snippet}")
            if note:
                lines.append(f"   💡 {'ليه مناسب ليك' if arabic else 'Why it fits'}: {note}")
            lines.append("")
    lines.append("---")
    lines.append("*الأسعار والتوفر ممكن يتغيروا — تأكد من صفحة كل منصة قبل ما تبدأ.*"
                 if arabic else
                 "*Prices and availability can change — confirm details on each platform's page.*")
    return "\n".join(lines).strip()


# Backwards-compatible name: the deterministic listing is the fallback.
def _fallback_listing(results: list[dict], plan: web_search.SearchPlan | None = None) -> str:
    return format_listing(results, plan or web_search.SearchPlan(topic="your topic"))


_URL_RE = re.compile(r"https?://|www\.|\[[^\]]*\]\(", re.IGNORECASE)


def _model_notes(ctx: AgentContext, results: list[dict],
                 plan: web_search.SearchPlan) -> dict[int, str]:
    """Optional one-line notes from the model, referenced by result number.

    Anything that is not clean JSON, references an unknown index, or contains
    a link is dropped — the listing stays fully deterministic without it.
    """

    numbered = [
        {"index": index, "title": item["title"], "platform": item.get("platform_label"),
         "kind": item.get("kind"), "snippet": str(item.get("snippet") or "")[:300]}
        for index, item in enumerate(results, start=1)
    ]
    prompt = render_prompt(
        "course_search",
        message=ctx.message,
        language="Arabic" if plan.language == "ar" else "English",
        results=json.dumps(numbered, ensure_ascii=False, indent=2),
    )
    try:
        parsed = parse_json_object(call_model(ctx, prompt))
    except AgentUnavailable:
        return {}
    raw_notes = (parsed or {}).get("notes")
    if not isinstance(raw_notes, dict):
        return {}
    notes: dict[int, str] = {}
    for key, value in raw_notes.items():
        try:
            index = int(key)
        except (TypeError, ValueError):
            continue
        note = " ".join(str(value or "").split())[:240]
        if 1 <= index <= len(results) and note and not _URL_RE.search(note):
            notes[index] = _escape_markdown(note)
    return notes


def run(ctx: AgentContext) -> AgentOutput:
    section_titles = [item.section for item in ctx.retrieved if item.section]
    plan = web_search.build_search_plan(ctx.message, section_titles=section_titles)
    arabic = plan.language == "ar"

    if not plan.topic:
        message = ("قولي الموضوع اللي عايز كورسات عنه، أو اختار ملف من Study context "
                   "وأنا أبحث عن شرح مشابه ليه."
                   if arabic else
                   "Tell me the topic you want courses for, or select a file in "
                   "**Study context** and I will search for similar material.")
        return AgentOutput(agent=AGENT_ID, content=message,
                           tool_label="Web search", tool_status="error", error=message)

    try:
        results, metadata = web_search.search_courses(plan, limit=5)
    except web_search.WebSearchError as exc:
        return AgentOutput(agent=AGENT_ID, content=str(exc),
                           tool_label="Web search unavailable",
                           tool_status="error", error=str(exc))

    if not results:
        if plan.explicit:
            names = " / ".join(p.label_en for p in plan.platforms)
            message = (f"ملقيتش نتائج موثقة على {names} عن **{plan.topic}**. "
                       "جرّب تكتب الموضوع بشكل أدق، أو اطلب البحث على يوتيوب."
                       if arabic else
                       f"No verified results on {names} for **{plan.topic}**. "
                       "Try naming the subject more specifically, or ask me to search YouTube.")
        else:
            message = (f"ملقيتش كورسات موثقة عن **{plan.topic}**. جرّب تكتب الموضوع بشكل أدق."
                       if arabic else
                       f"No verified courses found for **{plan.topic}**. "
                       "Try naming the subject more specifically.")
        return AgentOutput(agent=AGENT_ID, content=message,
                           tool_label="Searched the web", tool_status="done",
                           error="No verified web results were returned.")

    notes = _model_notes(ctx, results, plan)
    return AgentOutput(
        agent=AGENT_ID,
        content=format_listing(results, plan, notes),
        citations=retrieval.citations(ctx.retrieved),
        tool_label="Searched the web for courses",
        artifact_type="course_recommendations",
        artifact_title=f"Course recommendations — {plan.topic[:60]}",
        artifact_metadata={
            **metadata,
            "results": results,
            "file_ids": [str(file["id"]) for file in ctx.files],
        },
    )
