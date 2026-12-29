"""Deterministic intent routing for the Study Agent.

A small keyword/pattern classifier keeps routing predictable and testable. The
intent names match the agent modules; an explicit agent selection from the UI
bypasses this classifier.
"""

from __future__ import annotations

import re

AGENT_IDS = ("tutor", "summarizer", "quiz", "exam", "course_search", "video")
FILE_REQUIRED = {"summarizer", "quiz", "exam", "video"}

_PLATFORMS = (
    r"youtube|you tube|coursera|udemy|edx|khan academy|udacity|skillshare|"
    r"linkedin learning|mit ocw|opencourseware|freecodecamp|"
    r"يوتيوب|اليوتيوب|كورسيرا|يوديمي|إدكس|ادكس|أكاديمية خان|اكاديمية خان|يوداسيتي"
)
_SEARCH_VERBS = r"find|search|look for|show me|recommend|suggest|ابحث|دور|هات|رشح"
_COURSE_WORDS = (
    r"courses?|tutorials?|videos?|lessons?|playlists?|resources?|materials?|"
    r"دورات|دورة|كورسات|كورس|فيديوهات|شرح|مصادر|محاضرات"
)
# Strong search intent wins over video *generation*: "find a YouTube video
# course" / "دورات على اليوتيوب" is a search, "make a video lesson" is not.
_COURSE_SEARCH_STRONG = re.compile(
    rf"\b(?:{_SEARCH_VERBS})\b[^.?!]{{0,60}}(?:{_COURSE_WORDS}|{_PLATFORMS})"
    rf"|(?:{_PLATFORMS})[^.?!]{{0,40}}(?:{_COURSE_WORDS})"
    rf"|(?:{_COURSE_WORDS})[^.?!]{{0,30}}(?:على|من|on|from)\s+(?:{_PLATFORMS})"
    rf"|(?:ابحث|دور|هات)[^.?!]{{0,40}}(?:{_COURSE_WORDS}|{_PLATFORMS})",
    re.IGNORECASE,
)

_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("video", re.compile(
        r"\b(video|animation|animated lesson|video lesson|make a lesson|render)\b|فيديو|فديو|أنيميشن|انيميشن",
        re.IGNORECASE,
    )),
    ("exam", re.compile(
        r"\b(exam|midterm|mid-term|final exam|test paper|mock exam|mock test)\b|امتحان|اختبار نهائي|نموذج امتحان|ميدتيرم|فاينل|امتحان نهائي|نصف الترم|منتصف الترم",
        re.IGNORECASE,
    )),
    ("quiz", re.compile(
        r"\b(quiz|mcq|multiple choice|true or false|practice questions?|test me|ask me questions?)\b|كويز|اختبرني|أسئلة تدريب|اسئلة تدريب|اعطني أسئلة|اديني أسئلة|هات أسئلة",
        re.IGNORECASE,
    )),
    ("course_search", re.compile(
        r"\b(similar courses?|find (me )?(a |some )?courses?|course recommendations?|online courses?|"
        r"web search|search the web|related courses?|tutorials? (for|about|on)|resources? (for|about)|"
        r"youtube (videos?|tutorials?|courses?|playlists?)|videos? (about|on) .{0,40}youtube)\b"
        r"|دورات مشابهة|دورة مشابهة|دورات|كورسات|ابحث عن دورة|شرح على اليوتيوب|فيديوهات شرح|مصادر تعلم",
        re.IGNORECASE,
    )),
    ("summarizer", re.compile(
        r"\b(summar(y|ize|ise|izing|ising)|summary|revision notes|revision sheet|outline the (file|document|chapter)|tl;?dr)\b|ملخص|لخص|تلخيص|ملاحظات مراجعة",
        re.IGNORECASE,
    )),
]


def classify_intent(message: str, *, has_files: bool = False) -> str:
    text = (message or "").strip()
    if _COURSE_SEARCH_STRONG.search(text):
        return "course_search"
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
        if 1 <= value <= 60:
            return value
    return default


# ---------------------------------------------------------------------------
# Assessment setup: difficulty / exam-kind parsing, choice prompts, and the
# deterministic Python parameters (type mix + marks) behind quiz/exam.
# The model only writes questions; counts and marks are decided here.
# ---------------------------------------------------------------------------

DIFFICULTIES = ("easy", "medium", "hard")

DIFFICULTY_PROFILES: dict[str, dict] = {
    "easy": {
        "label_en": "Easy", "label_ar": "سهل",
        "bloom": "remember / understand",
        "guidance": (
            "EASY level (Bloom: remember/understand). Ask direct recall and "
            "definition questions with one clearly correct answer. Distractors "
            "must be plausible but clearly wrong to a student who read the "
            "material once. Short-answer questions ask for a term or one fact. "
            "No multi-step reasoning, no trick wording."
        ),
        # Share of each question type; article = short written answer.
        "mix": {"multiple_choice": 0.60, "true_false": 0.30, "article": 0.10},
        "marks_weight": {"multiple_choice": 2, "true_false": 2, "article": 3},
    },
    "medium": {
        "label_en": "Medium", "label_ar": "متوسط",
        "bloom": "understand / apply",
        "guidance": (
            "MEDIUM level (Bloom: understand/apply). Questions require "
            "explaining why/how, applying a concept to a small new example, "
            "or choosing between two similar concepts. Distractors are common "
            "misconceptions. Short-answer questions need 2-4 sentences of "
            "reasoning, not a single recalled term."
        ),
        "mix": {"multiple_choice": 0.50, "true_false": 0.25, "article": 0.25},
        "marks_weight": {"multiple_choice": 2, "true_false": 2, "article": 4},
    },
    "hard": {
        "label_en": "Hard", "label_ar": "صعب",
        "bloom": "analyze / evaluate",
        "guidance": (
            "HARD level (Bloom: analyze/evaluate). Questions combine two or "
            "more ideas from different parts of the material, present a "
            "scenario/case and ask for the best decision, or ask what happens "
            "if a condition changes. Distractors must be genuinely tempting: "
            "each wrong option should be right under a slightly different "
            "assumption. Article questions demand structured analysis with "
            "justification, comparison, or a worked multi-step solution."
        ),
        "mix": {"multiple_choice": 0.40, "true_false": 0.20, "article": 0.40},
        "marks_weight": {"multiple_choice": 4, "true_false": 3, "article": 8},
    },
}

# Exam shapes: question target and the hard marks cap. Marks are never
# invented by the model; distribute_marks() sums exactly to the cap.
EXAM_SHAPES: dict[str, dict] = {
    "midterm": {"questions": 24, "marks_cap": 25, "duration_minutes": 60,
                "label_en": "Midterm", "label_ar": "ميدتيرم"},
    "final": {"questions": 50, "marks_cap": 50, "duration_minutes": 120,
              "label_en": "Final", "label_ar": "فاينل"},
}
QUIZ_QUESTIONS = 10  # default quiz size, every difficulty
QUIZ_MARKS_CAP = 10

_DIFFICULTY_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("easy", re.compile(r"\b(easy|beginner|simple questions?)\b|سهل|سهلة|بسيط|للمبتدئين", re.IGNORECASE)),
    ("medium", re.compile(r"\b(medium|moderate|intermediate)\b|متوسط|متوسطة", re.IGNORECASE)),
    ("hard", re.compile(r"\b(hard|difficult|advanced|challenging)\b|صعب|صعبة|متقدم|تحدي", re.IGNORECASE)),
]
_EXAM_KIND_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("midterm", re.compile(r"\b(midterm|mid-term|mid term)\b|ميدتيرم|نصف الترم|منتصف الترم|امتحان نصفي", re.IGNORECASE)),
    ("final", re.compile(r"\b(final exam|final|end of term)\b|فاينل|امتحان نهائي|اختبار نهائي|نهاية الترم", re.IGNORECASE)),
]
# Encoded choice sent by the frontend buttons, e.g. "— difficulty: hard".
_ENCODED_DIFFICULTY = re.compile(r"difficulty\s*[:=]\s*(easy|medium|hard)", re.IGNORECASE)
_ENCODED_KIND = re.compile(r"exam\s*kind\s*[:=]\s*(midterm|final)", re.IGNORECASE)


def is_arabic(text: str) -> bool:
    return bool(re.search(r"[\u0600-\u06FF]", text or ""))


def parse_difficulty(message: str) -> str | None:
    """Difficulty the student actually stated, else None (we then ask)."""

    text = message or ""
    encoded = _ENCODED_DIFFICULTY.search(text)
    if encoded:
        return encoded.group(1).lower()
    for difficulty, pattern in _DIFFICULTY_PATTERNS:
        if pattern.search(text):
            return difficulty
    return None


def parse_exam_kind(message: str) -> str | None:
    text = message or ""
    encoded = _ENCODED_KIND.search(text)
    if encoded:
        return encoded.group(1).lower()
    for kind, pattern in _EXAM_KIND_PATTERNS:
        if pattern.search(text):
            return kind
    return None


def type_mix(total: int, difficulty: str) -> dict[str, int]:
    """Exact per-type counts for ``total`` questions (largest remainder)."""

    shares = DIFFICULTY_PROFILES[difficulty]["mix"]
    raw = {kind: total * share for kind, share in shares.items()}
    counts = {kind: int(value) for kind, value in raw.items()}
    leftover = total - sum(counts.values())
    for kind in sorted(raw, key=lambda k: raw[k] - counts[k], reverse=True):
        if leftover <= 0:
            break
        counts[kind] += 1
        leftover -= 1
    if total >= 3:  # every type present in a real quiz/exam
        for kind in counts:
            if counts[kind] == 0:
                donor = max(counts, key=lambda k: counts[k])
                counts[donor] -= 1
                counts[kind] += 1
    return counts


def distribute_marks(types: list[str], difficulty: str, cap: float,
                     target_questions: int) -> list[float]:
    """Per-question marks summing exactly to the (scaled) cap, in quarters.

    ``types`` are mix keys (multiple_choice/true_false/article). When fewer
    questions than the target were generated the total scales down
    proportionally instead of inflating each question's marks.
    """

    if not types:
        return []
    total = cap if len(types) >= target_questions else cap * len(types) / max(1, target_questions)
    units_total = max(len(types), round(total * 4))  # quarter-mark units
    weights = DIFFICULTY_PROFILES[difficulty]["marks_weight"]
    raw = [units_total * weights.get(kind, 2) / sum(weights.get(k, 2) for k in types)
           for kind in types]
    units = [max(1, int(value)) for value in raw]
    # Fix rounding drift deterministically on the largest remainders.
    order = sorted(range(len(types)), key=lambda i: raw[i] - int(raw[i]), reverse=True)
    index = 0
    while sum(units) < units_total:
        units[order[index % len(order)]] += 1
        index += 1
    index = 0
    while sum(units) > units_total:
        candidate = order[-(index % len(order)) - 1]
        if units[candidate] > 1:
            units[candidate] -= 1
        index += 1
        if index > 10000:
            break
    return [unit / 4 for unit in units]


def _choice_option(option_id: str, label_en: str, label_ar: str,
                   desc_en: str, desc_ar: str, message: str) -> dict:
    return {"id": option_id, "label_en": label_en, "label_ar": label_ar,
            "description_en": desc_en, "description_ar": desc_ar,
            "message": message}


_DIFFICULTY_DESCRIPTIONS = {
    "easy": ("Recall & definitions — mostly MCQ and true/false.",
             "تذكّر وتعريفات — أغلبها اختيار من متعدد وصح/غلط."),
    "medium": ("Understanding & application — mixed question types.",
               "فهم وتطبيق — أنواع أسئلة متنوعة."),
    "hard": ("Analysis & scenarios — tricky options, more written answers.",
             "تحليل ومواقف — اختيارات خادعة وأسئلة مقالية أكثر."),
}


def difficulty_choice(agent: str, pending_request: str) -> dict:
    """Choice-prompt metadata: three difficulty buttons for quiz/exam."""

    prefix = "Quiz" if agent == "quiz" else "Exam"
    options = []
    for difficulty in DIFFICULTIES:
        profile = DIFFICULTY_PROFILES[difficulty]
        desc_en, desc_ar = _DIFFICULTY_DESCRIPTIONS[difficulty]
        options.append(_choice_option(
            difficulty, profile["label_en"], profile["label_ar"], desc_en, desc_ar,
            f"{prefix}: {pending_request} — difficulty: {difficulty}",
        ))
    return {"type": "choice_prompt", "kind": f"{agent}_difficulty", "agent": agent,
            "pending_request": pending_request,
            "language": "ar" if is_arabic(pending_request) else "en",
            "options": options}


def exam_kind_choice(pending_request: str) -> dict:
    """Choice-prompt metadata: midterm vs final buttons."""

    options = []
    for kind in ("midterm", "final"):
        shape = EXAM_SHAPES[kind]
        options.append(_choice_option(
            kind, shape["label_en"], shape["label_ar"],
            f"~{shape['questions']} questions · {shape['marks_cap']} marks · "
            f"{shape['duration_minutes']} min",
            f"حوالي {shape['questions']} سؤال · {shape['marks_cap']} درجة · "
            f"{shape['duration_minutes']} دقيقة",
            f"Exam: {pending_request} — exam kind: {kind}",
        ))
    return {"type": "choice_prompt", "kind": "exam_setup", "agent": "exam",
            "pending_request": pending_request,
            "language": "ar" if is_arabic(pending_request) else "en",
            "options": options}


def pending_request_from_history(history: list[dict[str, str]], agent: str) -> str:
    """Original request behind a bare typed reply like just 'hard'/'صعب'."""

    pattern = dict(_PATTERNS)[agent]
    for item in reversed(history or []):
        if item.get("role") == "user" and pattern.search(str(item.get("content", ""))):
            return str(item["content"]).strip()
    return ""


def bare_choice_agent(message: str, history: list[dict[str, str]]) -> str | None:
    """Route a bare 'hard'/'midterm' reply back to its pending agent."""

    text = (message or "").strip()
    if len(text) > 30 or not (parse_difficulty(text) or parse_exam_kind(text)):
        return None
    for item in reversed(history or []):
        content = str(item.get("content", ""))
        if item.get("role") == "assistant":
            if "quiz difficulty" in content or "مستوى صعوبة الكويز" in content:
                return "quiz"
            if "exam" in content.lower() and ("difficulty" in content.lower()
                                              or "midterm" in content.lower()
                                              or "مستوى صعوبة الامتحان" in content
                                              or "ميدتيرم" in content):
                return "exam"
            return None
    return None
