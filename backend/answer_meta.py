"""Canonical route and citation metadata for SEMSTER AI answers."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

AnswerRoute = Literal["structured", "hybrid", "agentic", "student_record", "identity", "conversation", "none", "unknown"]
AnswerBasis = Literal["documents", "record", "both", "none"]
SourceKind = Literal["course", "study_plan", "requirement", "programme_note", "student_record"]

_PROGRAM_LABELS = {
    "data_science": "Data Science",
    "machine_intelligence": "Machine Intelligence",
    "iot_big_data": "IoT & Big Data Analytics",
}
_PROGRAM_PREFIXES = {"data_science": "ds", "machine_intelligence": "mi", "iot_big_data": "iot"}


def _program_key(value: Any) -> str | None:
    text = str(value or "").casefold().replace("_", " ").replace("-", " ")
    if text == "data science" or "data science" in text or "علوم البيانات" in text:
        return "data_science"
    if "machine intelligence" in text or "ذكاء الآلة" in text or "ذكاء الالة" in text:
        return "machine_intelligence"
    if "internet of things" in text or "big data" in text or "iot" == text or "انترنت الاشياء" in text:
        return "iot_big_data"
    return None


def _program_label(value: Any) -> str | None:
    key = _program_key(value)
    if key:
        return _PROGRAM_LABELS[key]
    return _optional_text(value)


def _row_dict(row: Any) -> dict[str, Any]:
    return dict(row) if not isinstance(row, dict) else row


def course_source(row: dict[str, Any], snippet: str | None = None) -> AnswerSource | None:
    """Build a citation from the actual courses table column names."""
    values = _row_dict(row)
    code = _optional_text(values.get("course_code") or values.get("source_course_code"))
    program_id = values.get("program_id") or values.get("program_name_en")
    program_key = _program_key(program_id)
    if not code or not program_key:
        return None
    name = _optional_text(values.get("name_en") or values.get("display_name_en") or values.get("source_name_en") or values.get("name_ar"))
    credits = values.get("credit_hours", values.get("source_credit_hours"))
    base_snippet = snippet if snippet is not None else name or code
    if credits is not None and "credit" not in base_snippet.casefold():
        base_snippet = f"{base_snippet} — {credits} credit hours"
    prefix = _PROGRAM_PREFIXES[program_key]
    return AnswerSource(
        id=f"{prefix}_course_{code}",
        kind="course",
        title=name or code,
        programme=_program_label(program_id),
        code=code,
        level=values.get("level_no") if isinstance(values.get("level_no"), (str, int)) else None,
        semester=values.get("semester_no") if isinstance(values.get("semester_no"), (str, int)) else None,
        snippet=_optional_text(base_snippet)[:240] if base_snippet else None,
        reference=f"Course catalogue • {code}",
    )


def plan_source(
    program_id: str,
    level_no: int | str,
    semester_no: int | str,
    snippet: str | None = None,
    placement_id: int | None = None,
) -> AnswerSource | None:
    """Build a citation for a study-plan slot without assuming unique course codes."""
    program_key = _program_key(program_id)
    if not program_key:
        return None
    label = _PROGRAM_LABELS[program_key]
    prefix = _PROGRAM_PREFIXES[program_key]
    return AnswerSource(
        id=f"{prefix}_{program_key}_level_{level_no}_semester_{semester_no}",
        kind="study_plan",
        title=f"{label} study plan",
        programme=label,
        level=level_no,
        semester=semester_no,
        snippet=snippet,
        reference=f"Study plan • {label} • Level {level_no} • Semester {semester_no}",
    )


@dataclass
class AnswerSource:
    id: str
    kind: SourceKind
    title: str
    programme: str | None = None
    code: str | None = None
    level: str | int | None = None
    semester: str | int | None = None
    snippet: str | None = None
    reference: str | None = None


@dataclass
class AnswerMeta:
    route: AnswerRoute = "none"
    basis: AnswerBasis = "none"
    latency_ms: float = 0.0
    warnings: list[str] = field(default_factory=list)
    sources: list[AnswerSource] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)
        result["latency_ms"] = round(self.latency_ms, 1)
        return result


def _optional_text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def source_from_rag(source: dict[str, Any]) -> AnswerSource | None:
    """Convert the RAG runtime's citation shape without exposing its full content."""
    source_id = _optional_text(source.get("id"))
    title = _optional_text(source.get("title"))
    if not source_id or not title:
        return None

    raw_kind = " ".join(
        str(source.get(key, "")) for key in ("kind", "type", "document_type")
    ).casefold().replace("_", " ")
    code = _optional_text(source.get("course_code") or source.get("code"))
    if "student" in raw_kind:
        kind: SourceKind = "student_record"
    elif "study plan" in raw_kind:
        kind = "study_plan"
    elif "requirement" in raw_kind or "rule" in raw_kind:
        kind = "requirement"
    elif "course" in raw_kind or code:
        kind = "course"
    else:
        kind = "programme_note"

    location = _optional_text(source.get("location"))
    reference = _optional_text(source.get("reference"))
    if reference and location and location not in reference:
        reference = f"{reference} · {location}"
    elif not reference:
        reference = location

    program = source.get("program") or source.get("programme") or source.get("program_id")
    level = source.get("level") if isinstance(source.get("level"), (str, int)) else None
    semester = source.get("semester") if isinstance(source.get("semester"), (str, int)) else None
    if kind == "course" and code and (program_key := _program_key(program)):
        source_id = f"{_PROGRAM_PREFIXES[program_key]}_course_{code}"
    elif kind == "study_plan" and program and level is not None and semester is not None:
        normalized_plan = plan_source(str(program), level, semester, placement_id=None)
        if normalized_plan:
            source_id = normalized_plan.id

    return AnswerSource(
        id=source_id,
        kind=kind,
        title=title,
        programme=_program_label(program),
        code=code,
        level=level,
        semester=semester,
        snippet=_optional_text(source.get("snippet")),
        reference=reference,
    )


def make_answer_meta(
    route: str,
    sources: list[dict[str, Any]],
    latency_ms: float,
    warnings: list[str] | None = None,
) -> AnswerMeta:
    valid_routes = {"structured", "hybrid", "agentic", "student_record", "identity", "conversation", "none", "unknown"}
    selected_route: AnswerRoute = route if route in valid_routes else "none"  # type: ignore[assignment]
    unique: list[AnswerSource] = []
    seen: set[str] = set()
    for raw in sources:
        item = source_from_rag(raw)
        if item and item.id not in seen:
            seen.add(item.id)
            unique.append(item)

    has_record = any(source.kind == "student_record" for source in unique)
    has_documents = any(source.kind != "student_record" for source in unique)
    basis: AnswerBasis = (
        "both" if has_record and has_documents else
        "record" if has_record else
        "documents" if has_documents else
        "none"
    )
    clean_warnings = list(dict.fromkeys(item.strip() for item in (warnings or []) if item.strip()))
    return AnswerMeta(
        route=selected_route,
        basis=basis,
        latency_ms=max(0.0, latency_ms),
        warnings=clean_warnings,
        sources=unique[:12],
    )


def legacy_answer_meta(sources: list[dict[str, Any]]) -> dict[str, Any]:
    """Represent pre-metadata conversations honestly when they are reloaded."""
    meta = make_answer_meta("unknown" if sources else "none", sources, 0.0)
    return meta.to_dict()
