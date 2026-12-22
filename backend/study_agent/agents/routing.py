"""Deterministic intent routing for the Study Agent.

A small keyword/pattern classifier keeps routing predictable and testable. The
intent names match the agent modules; an explicit agent selection from the UI
bypasses this classifier.
"""

from __future__ import annotations

import re

AGENT_IDS = ("tutor", "summarizer", "quiz", "exam", "course_search", "video")
FILE_REQUIRED = {"summarizer", "quiz", "exam", "video"}

_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("video", re.compile(
        r"\b(video|animation|animated lesson|video lesson|make a lesson|render)\b|فيديو|فديو|أنيميشن|انيميشن",
        re.IGNORECASE,
    )),
    ("exam", re.compile(
        r"\b(exam|midterm|final exam|test paper|mock exam|mock test)\b|امتحان|اختبار نهائي|نموذج امتحان",
        re.IGNORECASE,
    )),
    ("quiz", re.compile(
        r"\b(quiz|mcq|multiple choice|true or false|practice questions?|test me|ask me questions?)\b|كويز|اختبرني|أسئلة تدريب|اسئلة تدريب",
        re.IGNORECASE,
    )),
    ("course_search", re.compile(
        r"\b(similar courses?|find (me )?(a |some )?courses?|course recommendations?|online courses?|web search|search the web|related courses?)\b|دورات مشابهة|دورة مشابهة|كورسات|ابحث عن دورة",
        re.IGNORECASE,
    )),
    ("summarizer", re.compile(
        r"\b(summar(y|ize|ise|izing|ising)|summary|revision notes|revision sheet|outline the (file|document|chapter)|tl;?dr)\b|ملخص|لخص|تلخيص|ملاحظات مراجعة",
        re.IGNORECASE,
    )),
]


def classify_intent(message: str, *, has_files: bool = False) -> str:
    text = (message or "").strip()
    for intent, pattern in _PATTERNS:
        if pattern.search(text):
            # "explain ... in a video" intentionally routes to video.
            if intent == "summarizer" and re.search(r"\b(explain|اشرح)\b|شرح", text, re.IGNORECASE) and not has_files:
                # Summary without files is still handled by the summarizer, which asks for a file.
                pass
            return intent
    return "tutor"


def needs_file(intent: str) -> bool:
    return intent in FILE_REQUIRED


def parse_duration_minutes(message: str, default: int = 7) -> int:
    match = re.search(r"(\d+)\s*(?:-|\s)?\s*(?:minute|min|دقيقة|دقائق)", message, re.IGNORECASE)
    if match:
        value = int(match.group(1))
        if 1 <= value <= 60:
            return value
    return default


def parse_count(message: str, default: int = 4) -> int:
    match = re.search(r"\b(\d+)\s*(?:questions?|mcqs?|items?)\b|(\d+)\s*أسئلة", message, re.IGNORECASE)
    if match:
        value = int(next(group for group in match.groups() if group))
        if 1 <= value <= 20:
            return value
    return default
