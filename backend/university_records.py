"""Read-only access to the normalized academic records database."""

from __future__ import annotations

import json
import os
import re
import sqlite3
import unicodedata
from contextlib import closing
from pathlib import Path
from typing import Any


DEFAULT_ACADEMIC_DB = Path(__file__).resolve().parent.parent / "database" / "university_academic_records.db"
_ARABIC_DIGIT_TRANSLATION = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_ARABIC_DIACRITICS = re.compile(r"[\u064b-\u065f\u0670\u0640]")
_ARABIC_LETTER_TRANSLATION = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي"})


def normalize_academic_text(value: str) -> str:
    """Normalize Arabic digits and spelling variants for parsing user queries."""
    normalized = unicodedata.normalize("NFKC", value.casefold()).translate(_ARABIC_DIGIT_TRANSLATION)
    normalized = _ARABIC_DIACRITICS.sub("", normalized)
    return normalized.translate(_ARABIC_LETTER_TRANSLATION)


def extract_plan_part(value: str, part: str) -> int | None:
    """Extract a level or semester number from common English and Arabic phrasing."""
    if part not in {"level", "semester"}:
        raise ValueError("part must be 'level' or 'semester'")
    text = normalize_academic_text(value)
    ordinal = (
        r"(?:first|second|third|fourth|1st|2nd|3rd|4th|one|two|three|four|[1-4]|"
        r"اول|الاول|اولي|الاولي|اولى|الاولى|"
        r"ثاني|الثاني|الثانيه|الثانية|تاني|التاني|التانيه|التانية|"
        r"ثالث|الثالث|الثالثه|الثالثة|تالت|التالت|التالته|التالتة|"
        r"رابع|الرابع|الرابعه|الرابعة)"
    )
    if part == "level":
        patterns = (
            rf"\blevel\s*(?:number\s*)?({ordinal})\b",
            rf"\b(?:academic\s+)?year\s*(?:number\s*)?({ordinal})\b",
            rf"(?:لل|بال|ل|ب)?(?:ال)?مستوي\s*(?:رقم\s*)?({ordinal})",
            rf"(?:لل|بال|ل|ب)?(?:ال)?سن(?:ة|ه)\s*(?:رقم\s*)?({ordinal})",
            rf"({ordinal})\s+(?:ل)?(?:ال)?مستوي\b",
            rf"({ordinal})\s+(?:academic\s+)?year\b",
            rf"({ordinal})\s+(?:ال)?سن(?:ة|ه)\b",
        )
    else:
        patterns = (
            rf"\b(?:semester|term)\s*(?:number\s*)?({ordinal})\b",
            rf"\b({ordinal})\s+(?:semester|term)\b",
            rf"(?:ل|ب)?(?:ال)?(?:فصل(?:\s+الدراسي)?|ترم(?:\s+الدراسي)?)\s*({ordinal})",
            rf"({ordinal})\s*(?:ل)?(?:ال)?(?:ترم|فصل)\b",
        )
    values = {
        "first": 1, "1st": 1, "one": 1, "اول": 1, "الاول": 1, "اولي": 1, "الاولي": 1,
        "اولى": 1, "الاولى": 1, "second": 2, "2nd": 2, "two": 2, "ثاني": 2, "الثاني": 2,
        "الثانيه": 2, "الثانية": 2, "تاني": 2, "التاني": 2, "التانيه": 2, "التانية": 2,
        "third": 3, "3rd": 3, "three": 3, "ثالث": 3, "الثالث": 3, "الثالثه": 3,
        "الثالثة": 3, "تالت": 3, "التالت": 3, "التالته": 3, "التالتة": 3,
        "fourth": 4, "4th": 4, "four": 4, "رابع": 4, "الرابع": 4, "الرابعه": 4, "الرابعة": 4,
    }
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            token = match.group(1)
            return values.get(token, int(token) if token.isdigit() else None)
    return None


class AcademicDatabaseUnavailable(RuntimeError):
    """Raised when the separately built academic records database is unavailable."""


def academic_database_path() -> Path:
    configured = os.environ.get("SEMSTER_ACADEMIC_DB")
    return Path(configured).expanduser().resolve() if configured else DEFAULT_ACADEMIC_DB


def academic_database_ready() -> bool:
    return academic_database_path().is_file()


def _connect() -> sqlite3.Connection:
    path = academic_database_path()
    if not path.is_file():
        raise AcademicDatabaseUnavailable(
            "The academic database is missing. Run database/build_university_database.py first."
        )
    try:
        connection = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=5)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA query_only = ON")
        return connection
    except sqlite3.Error as exc:
        raise AcademicDatabaseUnavailable("The academic database could not be opened read-only.") from exc


def list_programs() -> list[dict[str, Any]]:
    with closing(_connect()) as connection:
        rows = connection.execute(
            """SELECT p.program_id,p.name_en,p.name_ar,
                p.faculty_en,p.faculty_ar,p.university_en,p.university_ar,
                f.file_name AS source_file,
                (SELECT COUNT(*) FROM courses c WHERE c.program_id=p.program_id) AS course_count,
                (SELECT COUNT(*) FROM students s WHERE s.program_id=p.program_id) AS synthetic_student_count
                FROM programs p LEFT JOIN source_files f ON f.source_file_id=p.source_file_id
                ORDER BY p.program_id"""
        ).fetchall()
    return [dict(row) for row in rows]


def list_students(program_id: str | None = None) -> list[dict[str, Any]]:
    sql = """SELECT s.student_id,s.display_name,s.display_name_ar,s.program_id,p.name_en AS program_name,
        s.enrollment_year,s.current_level,s.current_semester,s.last_level_completed,
        s.academic_status,s.gpa,s.gpa_scale,s.graduation_year,s.scenario_key,
        s.data_classification
        FROM students s JOIN programs p ON p.program_id=s.program_id"""
    parameters: tuple[Any, ...] = ()
    if program_id:
        sql += " WHERE s.program_id = ?"
        parameters = (program_id,)
    sql += " ORDER BY s.program_id,s.student_id"
    with closing(_connect()) as connection:
        rows = connection.execute(sql, parameters).fetchall()
    return [dict(row) for row in rows]


def get_student(student_id: str) -> dict[str, Any] | None:
    with closing(_connect()) as connection:
        student_row = connection.execute(
            """SELECT s.student_id,s.display_name,s.display_name_ar,s.program_id,p.name_en AS program_name,
                p.name_ar AS program_name_ar,s.enrollment_year,s.current_level,s.current_semester,
                s.last_level_completed,s.academic_status,s.gpa,s.gpa_scale,s.gpa_source,
                s.graduation_year,s.scenario_key,s.scenario_notes,s.data_classification
                FROM students s JOIN programs p ON p.program_id=s.program_id
                WHERE s.student_id=?""",
            (student_id,),
        ).fetchone()
        if student_row is None:
            return None
        student = dict(student_row)

        attempts_sql = """SELECT a.attempt_id,a.placement_id,p.source_course_code AS course_code,
            COALESCE(c.name_en,p.display_name_en,p.source_name_en) AS name_en,
            COALESCE(c.name_ar,p.display_name_ar,p.source_name_ar) AS name_ar,
            p.source_credit_hours AS credit_hours,sp.level_no,sp.semester_no,
            a.attempt_number,a.academic_term,a.letter_grade,a.grade_points,a.outcome,
            a.data_classification
            FROM student_course_attempts a
            JOIN study_plan_placements p ON p.placement_id=a.placement_id
            JOIN study_plans sp ON sp.study_plan_id=p.study_plan_id
            LEFT JOIN courses c ON c.course_id=p.course_id
            WHERE a.student_id=?
            ORDER BY sp.level_no,sp.semester_no,p.position_no,a.attempt_number"""
        attempts = [dict(row) for row in connection.execute(attempts_sql, (student_id,)).fetchall()]

        latest_sql = """SELECT a.attempt_id,a.placement_id,p.source_course_code AS course_code,
            COALESCE(c.name_en,p.display_name_en,p.source_name_en) AS name_en,
            COALESCE(c.name_ar,p.display_name_ar,p.source_name_ar) AS name_ar,
            p.source_credit_hours AS credit_hours,sp.level_no,sp.semester_no,
            a.attempt_number,a.academic_term,a.letter_grade,a.grade_points,a.outcome
            FROM student_course_attempts a
            JOIN study_plan_placements p ON p.placement_id=a.placement_id
            JOIN study_plans sp ON sp.study_plan_id=p.study_plan_id
            LEFT JOIN courses c ON c.course_id=p.course_id
            WHERE a.student_id=? AND a.attempt_id=(
                SELECT a2.attempt_id FROM student_course_attempts a2
                WHERE a2.student_id=a.student_id AND a2.placement_id=a.placement_id
                ORDER BY a2.attempt_number DESC LIMIT 1
            )
            ORDER BY sp.level_no,sp.semester_no,p.position_no"""
        latest = [dict(row) for row in connection.execute(latest_sql, (student_id,)).fetchall()]

        current_sql = """SELECT e.enrollment_id,e.placement_id,p.source_course_code AS course_code,
            COALESCE(c.name_en,p.display_name_en,p.source_name_en) AS name_en,
            COALESCE(c.name_ar,p.display_name_ar,p.source_name_ar) AS name_ar,
            p.source_credit_hours AS credit_hours,sp.level_no,sp.semester_no,
            e.academic_term,e.is_retake,e.data_classification
            FROM current_student_enrollments e
            JOIN study_plan_placements p ON p.placement_id=e.placement_id
            JOIN study_plans sp ON sp.study_plan_id=p.study_plan_id
            LEFT JOIN courses c ON c.course_id=p.course_id
            WHERE e.student_id=?
            ORDER BY sp.level_no,sp.semester_no,p.position_no"""
        current = [dict(row) for row in connection.execute(current_sql, (student_id,)).fetchall()]

        remaining_sql = """SELECT p.placement_id,p.course_id,p.source_course_code AS course_code,
            COALESCE(c.name_en,p.display_name_en,p.source_name_en) AS name_en,
            COALESCE(c.name_ar,p.display_name_ar,p.source_name_ar) AS name_ar,
            p.source_credit_hours AS credit_hours,sp.level_no,sp.semester_no,
            p.is_placeholder,p.is_elective_slot,c.prerequisite_text_as_printed
            FROM study_plan_placements p
            JOIN study_plans sp ON sp.study_plan_id=p.study_plan_id
            LEFT JOIN courses c ON c.course_id=p.course_id
            WHERE sp.program_id=?
              AND NOT EXISTS (
                SELECT 1 FROM student_course_attempts a
                WHERE a.student_id=? AND a.placement_id=p.placement_id
                  AND a.attempt_id=(
                    SELECT a2.attempt_id FROM student_course_attempts a2
                    WHERE a2.student_id=a.student_id AND a2.placement_id=a.placement_id
                    ORDER BY a2.attempt_number DESC LIMIT 1
                  )
                  AND a.outcome='passed'
              )
            ORDER BY sp.level_no,sp.semester_no,p.position_no"""
        remaining = [
            dict(row)
            for row in connection.execute(remaining_sql, (student["program_id"], student_id)).fetchall()
        ]

        passed_codes = {str(row["course_code"]).upper() for row in latest if row["outcome"] == "passed"}
        current_placement_ids = {int(row["placement_id"]) for row in current}
        for course in remaining:
            relations = []
            if course["course_id"] is not None:
                relations = [dict(row) for row in connection.execute(
                    "SELECT relation_type,related_course_code,relation_value_json FROM course_relations "
                    "WHERE course_id=? ORDER BY relation_type,position_no", (course["course_id"],)
                ).fetchall()]
            requirements: dict[str, list[dict[str, Any]]] = {"prerequisite": [], "corequisite": []}
            for relation in relations:
                try:
                    detail = json.loads(relation["relation_value_json"])
                except (json.JSONDecodeError, TypeError):
                    detail = {}
                code = relation["related_course_code"] or detail.get("code")
                requirements[relation["relation_type"]].append({
                    "course_code": code,
                    "name_en": detail.get("name_en"),
                    "name_ar": detail.get("name_ar"),
                    "passed": bool(code and str(code).upper() in passed_codes),
                })
            prerequisite_checks = requirements["prerequisite"]
            if prerequisite_checks:
                status = "recorded_prerequisites_passed" if all(item["passed"] for item in prerequisite_checks) else "recorded_prerequisites_not_all_passed"
            elif course["prerequisite_text_as_printed"]:
                status = "prerequisite_text_available_check_unresolved"
            else:
                status = "no_prerequisite_rule_recorded"
            course["is_currently_enrolled"] = int(course["placement_id"]) in current_placement_ids
            course["prerequisite_checks"] = prerequisite_checks
            course["corequisite_checks"] = requirements["corequisite"]
            course["prerequisite_status"] = status

    latest_by_outcome = {"passed": [], "failed": []}
    for row in latest:
        latest_by_outcome[row["outcome"]].append(row)
    student["passed_courses"] = latest_by_outcome["passed"]
    student["failed_courses"] = latest_by_outcome["failed"]
    student["course_attempts"] = attempts
    student["current_enrollments"] = current
    student["remaining_study_plan"] = remaining
    student["progress_counts"] = {
        "passed_placements": len(latest_by_outcome["passed"]),
        "failed_placements": len(latest_by_outcome["failed"]),
        "current_enrollments": len(current),
        "remaining_placements": len(remaining),
    }
    return student


def structured_university_lookup(
    query: str,
    program_id: str | None = None,
    limit: int = 12,
) -> list[dict[str, Any]]:
    """Return grounded course, study-plan, and program-rule records from SQLite."""
    text = query.casefold().translate(_ARABIC_DIGIT_TRANSLATION)
    normalized_text = normalize_academic_text(query)
    with closing(_connect()) as connection:
        def course_relations(course_id: int | None) -> list[str]:
            if course_id is None:
                return []
            rows = connection.execute(
                "SELECT relation_type,related_course_code,relation_value_json "
                "FROM course_relations WHERE course_id=? ORDER BY relation_type,position_no",
                (course_id,),
            ).fetchall()
            formatted = []
            for relation in rows:
                try:
                    detail = json.loads(relation["relation_value_json"])
                except (json.JSONDecodeError, TypeError):
                    detail = {}
                code_value = relation["related_course_code"] or detail.get("code")
                name = detail.get("name_en") or detail.get("name_ar")
                label = "Prerequisite" if relation["relation_type"] == "prerequisite" else "Corequisite"
                formatted.append(f"{label}: {code_value or ''}{f' — {name}' if name else ''}".strip())
            return formatted

        selected_program = None
        aliases = {
            "data_science": ("data science", "علوم البيانات"),
            "machine_intelligence": ("machine intelligence", "ذكاء الآلة", "ذكاء الالة"),
            "iot_big_data": ("internet of things", "big data", "انترنت الاشياء", "إنترنت الأشياء", "البيانات الضخمة"),
        }
        for candidate, values in aliases.items():
            if any(normalize_academic_text(value) in normalized_text for value in values) or (candidate == "iot_big_data" and re.search(r"\biot\b", normalized_text)):
                selected_program = candidate
                break
        if not selected_program:
            selected_program = program_id

        code_match = re.search(r"\b[A-Z]{2,6}\s*\d{2,4}\b", query.upper())
        code = re.sub(r"\s+", "", code_match.group(0)) if code_match else None
        is_plan = any(term in normalized_text for term in (
            "study plan", "study-plan", "curriculum", "plan", "semester", "term", "level", "year", "courses in", "course list", "subjects",
            "الخطة", "خطة", "الفصل", "الترم", "ترم", "المستوي", "مستوي", "السنة", "سنة", "مقررات", "مواد المستوى", "مواد الفصل", "مواد",
        ))

        def ordinal(part: str) -> int | None:
            return extract_plan_part(query, part)

        if is_plan:
            where = ["sp.program_id = ?"] if selected_program else []
            params: list[Any] = [selected_program] if selected_program else []
            level, semester = ordinal("level"), ordinal("semester")
            across_levels = any(term in normalized_text for term in (
                "all levels", "every level", "each level", "all academic years", "every academic year", "each year",
                "كل المستويات", "جميع المستويات", "كل مستوى", "كل السنوات", "كل سنة",
            ))
            # In an academic programme, "the first/second semester" without a
            # level normally means that semester in the first study year. Keep
            # an explicit all-levels request broad.
            if level is None and semester is not None and not across_levels:
                level = 1
            if level is not None:
                where.append("sp.level_no = ?")
                params.append(level)
            if semester is not None:
                where.append("sp.semester_no = ?")
                params.append(semester)
            plans = connection.execute(
                "SELECT sp.study_plan_id,sp.program_id,sp.level_no,sp.semester_no,"
                "p.name_en,p.name_ar,sp.level_name_en,sp.level_name_ar,sp.semester_name_en,sp.semester_name_ar "
                "FROM study_plans sp JOIN programs p ON p.program_id=sp.program_id "
                + ("WHERE " + " AND ".join(where) + " " if where else "")
                + "ORDER BY sp.program_id,sp.level_no,sp.semester_no LIMIT ?",
                (*params, max(1, min(limit, 24))),
            ).fetchall()
            records: list[dict[str, Any]] = []
            for plan in plans:
                placements = connection.execute(
                    "SELECT p.course_id,p.source_course_code,p.display_name_en,p.display_name_ar,p.source_name_en,p.source_name_ar,"
                    "p.source_credit_hours,p.is_elective_slot,p.is_placeholder,c.prerequisite_text_as_printed "
                    "FROM study_plan_placements p LEFT JOIN courses c ON c.course_id=p.course_id "
                    "WHERE p.study_plan_id=? ORDER BY p.position_no", (plan["study_plan_id"],)
                ).fetchall()
                entries = []
                for item in placements:
                    name_en = item["display_name_en"] or item["source_name_en"] or ""
                    name_ar = item["display_name_ar"] or item["source_name_ar"] or ""
                    names = " / ".join(name for name in (name_en, name_ar) if name)
                    line = f"- {item['source_course_code']} — {names}"
                    if item["source_credit_hours"] is not None:
                        line += f" ({item['source_credit_hours']} credit hours)"
                    if item["prerequisite_text_as_printed"]:
                        line += f"; prerequisites: {item['prerequisite_text_as_printed']}"
                    line += "".join(f"; {relation}" for relation in course_relations(item["course_id"]))
                    entries.append(line)
                title = f"{plan['name_en']} ({plan['name_ar']}) · Level {plan['level_no']} · Semester {plan['semester_no']}"
                content = "\n".join([title, *entries])
                records.append({"id": f"plan-{plan['program_id']}-{plan['level_no']}-{plan['semester_no']}", "page_content": content,
                    "metadata": {"id": f"plan-{plan['program_id']}-{plan['level_no']}-{plan['semester_no']}", "document_type": "study_plan",
                        "program_id": plan["program_id"], "program_name_en": plan["name_en"], "program_name_ar": plan["name_ar"],
                        "level": plan["level_no"], "semester": plan["semester_no"], "title": title}})
            if records:
                return records
        if code or not is_plan:
            sql = (
                "SELECT c.course_id,c.course_code,c.name_en,c.name_ar,c.credit_hours,c.lecture_hours,c.lab_or_tutorial_hours,"
                "c.course_type,c.prerequisite_text_as_printed,c.description_en,c.description_ar,c.source_pages_json,"
                "f.file_name,p.program_id,p.name_en AS program_name_en,p.name_ar AS program_name_ar "
                "FROM courses c JOIN programs p ON p.program_id=c.program_id "
                "JOIN source_files f ON f.source_file_id=c.source_file_id"
            )
            conditions: list[str] = []
            params = []
            if selected_program:
                conditions.append("c.program_id = ?")
                params.append(selected_program)
            if code:
                conditions.append("UPPER(c.course_code) = ?")
                params.append(code)
            else:
                ignored = {"what", "which", "about", "course", "courses", "tell", "me", "the", "for", "and", "with", "from", "give", "show", "is", "are", "of", "في", "ما", "هو", "هي", "عن", "من", "على", "و", "اي", "أي", "المقرر", "مقرر", "المادة", "مادة"}
                terms = [term for term in re.findall(r"[\w\u0600-\u06ff]+", text) if len(term) > 2 and term not in ignored][:6]
                for term in terms:
                    conditions.append("(LOWER(COALESCE(c.name_en,'')) LIKE ? OR LOWER(COALESCE(c.name_ar,'')) LIKE ? OR LOWER(COALESCE(c.description_en,'')) LIKE ? OR LOWER(COALESCE(c.description_ar,'')) LIKE ?)")
                    params.extend([f"%{term}%"] * 4)
            if conditions:
                sql += " WHERE " + " AND ".join(conditions)
            sql += " ORDER BY CASE WHEN UPPER(c.course_code)=? THEN 0 ELSE 1 END,c.course_code LIMIT ?"
            params.extend([code or "", max(1, min(limit, 24))])
            courses = connection.execute(sql, params).fetchall()
            records = []
            for row in courses:
                content = "\n".join(part for part in [
                    f"Program: {row['program_name_en']}", f"Course Code: {row['course_code']}",
                    f"Course Name: {row['name_en']}" if row["name_en"] else "",
                    f"Arabic Course Name: {row['name_ar']}" if row["name_ar"] else "",
                    f"Credit Hours: {row['credit_hours']}" if row["credit_hours"] is not None else "",
                    f"Lecture Hours: {row['lecture_hours']}" if row["lecture_hours"] is not None else "",
                    f"Lab or Tutorial Hours: {row['lab_or_tutorial_hours']}" if row["lab_or_tutorial_hours"] is not None else "",
                    f"Course Type: {row['course_type']}" if row["course_type"] else "",
                    f"Prerequisites: {row['prerequisite_text_as_printed']}" if row["prerequisite_text_as_printed"] else "",
                    *course_relations(row["course_id"]),
                    f"Description: {row['description_en']}" if row["description_en"] else "",
                    f"Arabic Description: {row['description_ar']}" if row["description_ar"] else "",
                ] if part)
                pages = json.loads(row["source_pages_json"] or "[]")
                records.append({"id": f"course-{row['program_id']}-{row['course_code']}", "page_content": content,
                    "metadata": {"id": f"course-{row['program_id']}-{row['course_code']}", "document_type": "course",
                        "course_code": row["course_code"], "course_name_en": row["name_en"], "course_name_ar": row["name_ar"],
                        "program_id": row["program_id"], "program_name_en": row["program_name_en"], "program_name_ar": row["program_name_ar"],
                        "source_file": row["file_name"], "source_pages": pages}})
            if records:
                return records

        # Program notes, requirement groups, and extraction notes are small
        # tables, so rank them deterministically in Python instead of requiring
        # every query word to appear in the same row.
        ignored = {
            "what", "which", "when", "where", "about", "course", "courses", "tell", "me", "the", "for", "and", "with", "from", "give", "show", "is", "are", "of", "in", "to", "a", "an", "how", "many",
            "في", "ما", "ماذا", "متى", "أين", "اين", "هو", "هي", "عن", "من", "على", "و", "اي", "أي", "ماهي", "ماهي", "المقرر", "مقرر", "المادة", "مادة", "كم", "هل", "لل", "لـ",
        }
        terms = list(dict.fromkeys(
            term for term in re.findall(r"[\w\u0600-\u06ff]+", text)
            if len(term) > 2 and term not in ignored
        ))[:10]
        if terms:
            # All three lookups below join their source table to programs, so
            # qualify this shared filter to avoid SQLite's ambiguous-column error.
            scope = " WHERE p.program_id=?" if selected_program else ""
            scope_args: tuple[Any, ...] = (selected_program,) if selected_program else ()
            candidates: list[tuple[int, int, str, dict[str, Any]]] = []

            def add_candidate(
                *, record_id: str, kind: str, program: str, title_fields: tuple[Any, ...],
                body_fields: tuple[Any, ...], program_name: str, program_name_ar: str,
                priority: int, source_page: int | None = None,
            ) -> None:
                title = " ".join(str(value or "") for value in title_fields).casefold()
                body = " ".join(str(value or "") for value in body_fields).casefold()
                score = sum((3 if term in title else 1 if term in body else 0) for term in terms)
                if score < (2 if len(terms) == 1 else 3):
                    return
                headings = {
                    "regulations": "Official program note",
                    "requirement_group": "Official recorded requirement group",
                    "source_note": "Source extraction note; this records a source ambiguity, not an additional academic rule",
                }
                content = "\n".join((headings[kind], *(str(value) for value in (*title_fields, *body_fields) if value)))
                record = {
                    "id": record_id,
                    "page_content": content,
                    "metadata": {
                        "id": record_id, "document_type": kind, "program_id": program,
                        "program_name_en": program_name, "program_name_ar": program_name_ar,
                        "title": next((str(value) for value in title_fields if value), record_id),
                        **({"source_page": source_page} if source_page is not None else {}),
                    },
                }
                candidates.append((score, priority, record_id, record))

            for row in connection.execute(
                "SELECT n.note_id,n.page_number,n.section_en,n.section_ar,n.text_en,n.text_ar,p.program_id,p.name_en,p.name_ar "
                "FROM program_notes n JOIN programs p ON p.program_id=n.program_id" + scope,
                scope_args,
            ).fetchall():
                add_candidate(
                    record_id=f"program-note-{row['program_id']}-{row['note_id']}", kind="regulations",
                    program=row["program_id"], title_fields=(row["section_en"], row["section_ar"]),
                    body_fields=(row["text_en"], row["text_ar"]), program_name=row["name_en"],
                    program_name_ar=row["name_ar"], priority=1, source_page=row["page_number"],
                )

            for row in connection.execute(
                "SELECT g.requirement_group_id,g.source_group_id,g.title_en,g.title_ar,g.total_credit_hours_as_printed,"
                "g.notes_en,g.notes_ar,p.program_id,p.name_en,p.name_ar,"
                "(SELECT GROUP_CONCAT(c.course_code || ' — ' || COALESCE(c.name_en,c.name_ar,''), char(10)) "
                "FROM courses c WHERE c.program_id=g.program_id AND c.requirement_group_source_id=g.source_group_id) AS course_list "
                "FROM requirement_groups g "
                "JOIN programs p ON p.program_id=g.program_id" + scope,
                scope_args,
            ).fetchall():
                hours = row["total_credit_hours_as_printed"]
                add_candidate(
                    record_id=f"requirement-group-{row['program_id']}-{row['source_group_id']}", kind="requirement_group",
                    program=row["program_id"], title_fields=(row["title_en"], row["title_ar"]),
                    body_fields=((f"Credit hours as printed: {hours}" if hours is not None else ""), row["notes_en"], row["notes_ar"], row["course_list"]),
                    program_name=row["name_en"], program_name_ar=row["name_ar"], priority=0,
                )

            for row in connection.execute(
                "SELECT n.extraction_note_id,n.item,n.note,n.page_number,p.program_id,p.name_en,p.name_ar "
                "FROM extraction_notes n JOIN programs p ON p.program_id=n.program_id" + scope,
                scope_args,
            ).fetchall():
                page = f"Source page: {row['page_number']}" if row["page_number"] is not None else ""
                add_candidate(
                    record_id=f"extraction-note-{row['program_id']}-{row['extraction_note_id']}", kind="source_note",
                    program=row["program_id"], title_fields=(row["item"],), body_fields=(row["note"], page),
                    program_name=row["name_en"], program_name_ar=row["name_ar"], priority=2, source_page=row["page_number"],
                )

            candidates.sort(key=lambda item: (-item[0], item[1], item[2]))
            return [item[3] for item in candidates[:max(1, min(limit, 12))]]
    return []


def institution_profile_records() -> list[dict[str, Any]]:
    """Return university and faculty names recorded in the official catalogues."""
    with closing(_connect()) as connection:
        row = connection.execute(
            """SELECT p.university_en,p.university_ar,p.faculty_en,p.faculty_ar,f.file_name AS source_file
               FROM programs p LEFT JOIN source_files f ON f.source_file_id=p.source_file_id
               WHERE COALESCE(university_en,'') <> '' OR COALESCE(university_ar,'') <> ''
                  OR COALESCE(faculty_en,'') <> '' OR COALESCE(faculty_ar,'') <> ''
               ORDER BY p.program_id LIMIT 1"""
        ).fetchone()
    if row is None:
        return []
    labels = (
        ("University", row["university_en"]),
        ("اسم الجامعة", row["university_ar"]),
        ("Faculty", row["faculty_en"]),
        ("اسم الكلية", row["faculty_ar"]),
    )
    content = "\n".join(f"{label}: {value}" for label, value in labels if value)
    return [{
        "id": "institution-profile",
        "page_content": content,
        "metadata": {
            "id": "institution-profile",
            "document_type": "programme_note",
            "title": "University and faculty identity",
            "source_file": row["source_file"],
        },
    }]


def program_profile_records() -> list[dict[str, Any]]:
    """Return the programme options so an unscoped plan request can be clarified."""
    records = []
    for program in list_programs():
        content = "\n".join(
            line for line in (
                f"Programme: {program['name_en']}" if program.get("name_en") else "",
                f"اسم البرنامج: {program['name_ar']}" if program.get("name_ar") else "",
                f"University: {program['university_en']}" if program.get("university_en") else "",
                f"اسم الجامعة: {program['university_ar']}" if program.get("university_ar") else "",
                f"Faculty: {program['faculty_en']}" if program.get("faculty_en") else "",
                f"اسم الكلية: {program['faculty_ar']}" if program.get("faculty_ar") else "",
            ) if line
        )
        records.append({
            "id": f"program-profile-{program['program_id']}",
            "page_content": content,
            "metadata": {
                "id": f"program-profile-{program['program_id']}",
                "document_type": "programme_note",
                "program_id": program["program_id"],
                "program_name_en": program.get("name_en"),
                "program_name_ar": program.get("name_ar"),
                "title": program.get("name_en") or program["program_id"],
                "source_file": program.get("source_file"),
            },
        })
    return records
