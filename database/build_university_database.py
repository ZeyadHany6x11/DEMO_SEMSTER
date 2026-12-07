"""Build SEMSTER's official academic catalog and synthetic student database.

The builder uses only Python's standard library (including sqlite3). Source catalog
and study-plan JSON files live beside this script in ``source_data`` by default.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import secrets
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


DATABASE_DIR = Path(__file__).resolve().parent
DEFAULT_DB = DATABASE_DIR / "university_academic_records.db"
DEFAULT_SQL = DATABASE_DIR / "university_academic_records.sql"

PROGRAM_FILES = {
    "data_science": "data_science.json",
    "machine_intelligence": "machine_intelligence.json",
    "iot_big_data": "iot_big_data.json",
}

SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE database_metadata (
    metadata_key TEXT PRIMARY KEY,
    metadata_value TEXT NOT NULL
);
CREATE TABLE source_files (
    source_file_id INTEGER PRIMARY KEY,
    file_name TEXT NOT NULL UNIQUE,
    source_type TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    source_json_bytes INTEGER NOT NULL CHECK (source_json_bytes >= 0)
);
CREATE TABLE programs (
    program_id TEXT PRIMARY KEY,
    name_en TEXT NOT NULL,
    name_ar TEXT,
    faculty_en TEXT,
    faculty_ar TEXT,
    university_en TEXT,
    university_ar TEXT,
    source_pdf_name TEXT,
    source_page_count INTEGER CHECK (source_page_count IS NULL OR source_page_count >= 0),
    source_file_id INTEGER NOT NULL REFERENCES source_files(source_file_id),
    source_json TEXT NOT NULL CHECK (json_valid(source_json))
);
CREATE TABLE program_notes (
    note_id INTEGER PRIMARY KEY,
    program_id TEXT NOT NULL REFERENCES programs(program_id) ON DELETE CASCADE,
    position_no INTEGER NOT NULL CHECK (position_no > 0),
    page_number INTEGER,
    section_en TEXT,
    section_ar TEXT,
    text_en TEXT,
    text_ar TEXT,
    source_json TEXT NOT NULL CHECK (json_valid(source_json)),
    UNIQUE (program_id, position_no)
);
CREATE TABLE requirement_groups (
    requirement_group_id INTEGER PRIMARY KEY,
    program_id TEXT NOT NULL REFERENCES programs(program_id) ON DELETE CASCADE,
    source_group_id TEXT NOT NULL,
    title_en TEXT,
    title_ar TEXT,
    total_credit_hours_as_printed NUMERIC,
    notes_en TEXT,
    notes_ar TEXT,
    source_json TEXT NOT NULL CHECK (json_valid(source_json)),
    UNIQUE (program_id, source_group_id),
    UNIQUE (requirement_group_id, program_id)
);
CREATE TABLE courses (
    course_id INTEGER PRIMARY KEY,
    program_id TEXT NOT NULL REFERENCES programs(program_id) ON DELETE CASCADE,
    course_code TEXT NOT NULL,
    name_en TEXT,
    name_ar TEXT,
    credit_hours NUMERIC,
    lecture_hours NUMERIC,
    lab_or_tutorial_hours NUMERIC,
    course_type TEXT,
    requirement_group_source_id TEXT,
    prerequisite_text_as_printed TEXT,
    description_en TEXT,
    description_ar TEXT,
    source_pages_json TEXT NOT NULL CHECK (json_valid(source_pages_json)),
    source_file_id INTEGER NOT NULL REFERENCES source_files(source_file_id),
    source_json TEXT NOT NULL CHECK (json_valid(source_json)),
    UNIQUE (program_id, course_code),
    UNIQUE (course_id, program_id),
    FOREIGN KEY (program_id, requirement_group_source_id)
        REFERENCES requirement_groups(program_id, source_group_id)
);
CREATE TABLE requirement_group_courses (
    requirement_group_id INTEGER NOT NULL REFERENCES requirement_groups(requirement_group_id) ON DELETE CASCADE,
    position_no INTEGER NOT NULL CHECK (position_no > 0),
    source_course_code TEXT NOT NULL,
    course_id INTEGER REFERENCES courses(course_id),
    source_json TEXT NOT NULL CHECK (json_valid(source_json)),
    PRIMARY KEY (requirement_group_id, position_no)
);
CREATE TABLE course_relations (
    course_relation_id INTEGER PRIMARY KEY,
    course_id INTEGER NOT NULL REFERENCES courses(course_id) ON DELETE CASCADE,
    relation_type TEXT NOT NULL CHECK (relation_type IN ('prerequisite', 'corequisite')),
    position_no INTEGER NOT NULL CHECK (position_no > 0),
    related_course_code TEXT,
    related_course_id INTEGER REFERENCES courses(course_id),
    relation_value_json TEXT NOT NULL CHECK (json_valid(relation_value_json)),
    UNIQUE (course_id, relation_type, position_no)
);
CREATE TABLE extraction_notes (
    extraction_note_id INTEGER PRIMARY KEY,
    program_id TEXT NOT NULL REFERENCES programs(program_id) ON DELETE CASCADE,
    source_file_id INTEGER NOT NULL REFERENCES source_files(source_file_id),
    position_no INTEGER NOT NULL CHECK (position_no > 0),
    page_number INTEGER,
    item TEXT,
    note TEXT,
    source_json TEXT NOT NULL CHECK (json_valid(source_json)),
    UNIQUE (program_id, position_no)
);
CREATE TABLE study_plans (
    study_plan_id INTEGER PRIMARY KEY,
    program_id TEXT NOT NULL REFERENCES programs(program_id) ON DELETE CASCADE,
    level_no INTEGER NOT NULL CHECK (level_no > 0),
    semester_no INTEGER NOT NULL CHECK (semester_no > 0),
    level_name_en TEXT,
    level_name_ar TEXT,
    semester_name_en TEXT,
    semester_name_ar TEXT,
    source_file_id INTEGER NOT NULL REFERENCES source_files(source_file_id),
    source_json TEXT NOT NULL CHECK (json_valid(source_json)),
    UNIQUE (program_id, level_no, semester_no)
);
CREATE TABLE study_plan_placements (
    placement_id INTEGER PRIMARY KEY,
    study_plan_id INTEGER NOT NULL REFERENCES study_plans(study_plan_id) ON DELETE CASCADE,
    position_no INTEGER NOT NULL CHECK (position_no > 0),
    course_id INTEGER REFERENCES courses(course_id),
    source_course_code TEXT NOT NULL,
    source_name_en TEXT,
    source_name_ar TEXT,
    source_credit_hours NUMERIC,
    display_name_en TEXT,
    display_name_ar TEXT,
    is_placeholder INTEGER NOT NULL CHECK (is_placeholder IN (0, 1)),
    is_elective_slot INTEGER NOT NULL CHECK (is_elective_slot IN (0, 1)),
    source_file_id INTEGER NOT NULL REFERENCES source_files(source_file_id),
    source_json TEXT NOT NULL CHECK (json_valid(source_json)),
    UNIQUE (study_plan_id, position_no)
);
CREATE TABLE students (
    student_id TEXT PRIMARY KEY,
    display_name TEXT NOT NULL,
    display_name_ar TEXT NOT NULL,
    program_id TEXT NOT NULL REFERENCES programs(program_id),
    enrollment_year INTEGER NOT NULL CHECK (enrollment_year BETWEEN 2000 AND 2100),
    current_level INTEGER CHECK (current_level IS NULL OR current_level BETWEEN 1 AND 10),
    current_semester INTEGER CHECK (current_semester IS NULL OR current_semester BETWEEN 1 AND 4),
    last_level_completed INTEGER CHECK (last_level_completed IS NULL OR last_level_completed BETWEEN 0 AND 10),
    academic_status TEXT NOT NULL CHECK (academic_status IN ('active', 'academic_probation', 'graduated')),
    gpa NUMERIC CHECK (gpa IS NULL OR (gpa >= 0 AND gpa <= 4)),
    gpa_scale NUMERIC NOT NULL DEFAULT 4.0 CHECK (gpa_scale = 4.0),
    gpa_source TEXT NOT NULL CHECK (gpa_source = 'synthetic_test_data'),
    graduation_year INTEGER CHECK (graduation_year IS NULL OR graduation_year BETWEEN 2000 AND 2100),
    scenario_key TEXT NOT NULL,
    scenario_notes TEXT NOT NULL,
    data_classification TEXT NOT NULL DEFAULT 'synthetic_test_data'
        CHECK (data_classification = 'synthetic_test_data'),
    CHECK (
        (academic_status = 'graduated' AND current_level IS NULL AND current_semester IS NULL AND graduation_year IS NOT NULL)
        OR (academic_status != 'graduated' AND current_level IS NOT NULL AND current_semester IS NOT NULL AND graduation_year IS NULL)
    )
);
CREATE TABLE student_credentials (
    student_id TEXT PRIMARY KEY REFERENCES students(student_id) ON DELETE CASCADE,
    salt_hex TEXT NOT NULL,
    password_hash_hex TEXT NOT NULL,
    hash_iterations INTEGER NOT NULL CHECK (hash_iterations >= 100000),
    must_change_password INTEGER NOT NULL DEFAULT 1 CHECK (must_change_password IN (0, 1)),
    updated_at_utc TEXT NOT NULL,
    data_classification TEXT NOT NULL DEFAULT 'synthetic_test_data'
        CHECK (data_classification = 'synthetic_test_data')
);
CREATE TABLE student_course_attempts (
    attempt_id INTEGER PRIMARY KEY,
    student_id TEXT NOT NULL REFERENCES students(student_id) ON DELETE CASCADE,
    placement_id INTEGER NOT NULL REFERENCES study_plan_placements(placement_id),
    attempt_number INTEGER NOT NULL CHECK (attempt_number > 0),
    academic_term TEXT NOT NULL,
    letter_grade TEXT NOT NULL,
    grade_points NUMERIC NOT NULL CHECK (grade_points >= 0 AND grade_points <= 4),
    outcome TEXT NOT NULL CHECK (outcome IN ('passed', 'failed')),
    data_classification TEXT NOT NULL DEFAULT 'synthetic_test_data'
        CHECK (data_classification = 'synthetic_test_data'),
    UNIQUE (student_id, placement_id, attempt_number)
);
CREATE TABLE current_student_enrollments (
    enrollment_id INTEGER PRIMARY KEY,
    student_id TEXT NOT NULL REFERENCES students(student_id) ON DELETE CASCADE,
    placement_id INTEGER NOT NULL REFERENCES study_plan_placements(placement_id),
    academic_term TEXT NOT NULL,
    is_retake INTEGER NOT NULL DEFAULT 0 CHECK (is_retake IN (0, 1)),
    data_classification TEXT NOT NULL DEFAULT 'synthetic_test_data'
        CHECK (data_classification = 'synthetic_test_data'),
    UNIQUE (student_id, placement_id, academic_term)
);
CREATE TABLE data_quality_issues (
    issue_id INTEGER PRIMARY KEY,
    program_id TEXT REFERENCES programs(program_id),
    category TEXT NOT NULL,
    severity TEXT NOT NULL CHECK (severity IN ('info', 'warning', 'unresolved')),
    source_file_name TEXT NOT NULL,
    source_locator TEXT NOT NULL,
    summary TEXT NOT NULL,
    details_json TEXT NOT NULL CHECK (json_valid(details_json))
);
CREATE INDEX idx_courses_program_code ON courses(program_id, course_code);
CREATE INDEX idx_plans_program_level_semester ON study_plans(program_id, level_no, semester_no);
CREATE INDEX idx_placements_course ON study_plan_placements(course_id);
CREATE INDEX idx_placements_source_code ON study_plan_placements(source_course_code);
CREATE INDEX idx_attempts_student_outcome ON student_course_attempts(student_id, outcome);
CREATE INDEX idx_attempts_placement ON student_course_attempts(placement_id, student_id, attempt_number);
CREATE INDEX idx_current_enrollments_student ON current_student_enrollments(student_id, academic_term);
CREATE INDEX idx_students_program ON students(program_id, academic_status);
"""


STUDENT_FIXTURES = [
    # Seven Data Science students: first year through graduation.
    ("SYN-DS-001", "data_science", 2026, 1, 1, "active", None, 0, "first_year", "First-year student at the start of the first semester; no completed courses yet."),
    ("SYN-DS-002", "data_science", 2026, 1, 2, "active", 3.42, 1, "first_year_progress", "First-year student who passed the first semester and is taking the second semester."),
    ("SYN-DS-003", "data_science", 2025, 2, 1, "active", 2.94, 1, "passed_with_retake", "Second-year student with a failed attempt followed by a successful retake."),
    ("SYN-DS-004", "data_science", 2025, 2, 2, "academic_probation", 1.68, 1, "pending_retake", "Second-year student on synthetic academic probation with one failed course currently being retaken."),
    ("SYN-DS-005", "data_science", 2024, 3, 1, "active", 3.08, 1, "third_year", "Third-year student who completed prior semesters and retook one previously failed course."),
    ("SYN-DS-006", "data_science", 2023, 4, 1, "active", 3.57, 1, "near_graduation", "Final-year student close to graduation, currently taking the first semester of level four."),
    ("SYN-DS-007", "data_science", 2022, None, None, "graduated", 3.36, 1, "graduated", "Synthetic graduate with all study-plan placements recorded as passed."),
    # Seven Machine Intelligence students.
    ("SYN-MI-001", "machine_intelligence", 2026, 1, 1, "active", None, 0, "first_year", "First-year student at the start of the first semester; no completed courses yet."),
    ("SYN-MI-002", "machine_intelligence", 2026, 1, 2, "active", 3.61, 1, "first_year_progress", "First-year student who passed the first semester and is taking the second semester."),
    ("SYN-MI-003", "machine_intelligence", 2025, 2, 1, "active", 2.81, 1, "passed_with_retake", "Second-year student with a failed attempt followed by a successful retake."),
    ("SYN-MI-004", "machine_intelligence", 2025, 2, 2, "academic_probation", 1.74, 1, "pending_retake", "Second-year student on synthetic academic probation with one failed course currently being retaken."),
    ("SYN-MI-005", "machine_intelligence", 2024, 3, 1, "active", 3.17, 1, "third_year", "Third-year student with one previously failed course successfully retaken."),
    ("SYN-MI-006", "machine_intelligence", 2023, 4, 1, "active", 3.49, 1, "near_graduation", "Final-year student close to graduation, currently taking the first semester of level four."),
    ("SYN-MI-007", "machine_intelligence", 2022, None, None, "graduated", 3.71, 1, "graduated", "Synthetic graduate with all study-plan placements recorded as passed."),
    # Six IoT and Big Data Analytics students.
    ("SYN-IOT-001", "iot_big_data", 2026, 1, 1, "active", None, 0, "first_year", "First-year student at the start of the first semester; no completed courses yet."),
    ("SYN-IOT-002", "iot_big_data", 2026, 1, 2, "active", 3.27, 1, "first_year_progress", "First-year student who passed the first semester and is taking the second semester."),
    ("SYN-IOT-003", "iot_big_data", 2025, 2, 2, "academic_probation", 1.92, 1, "pending_retake", "Second-year student with a failed course from an earlier semester enrolled again this term."),
    ("SYN-IOT-004", "iot_big_data", 2024, 3, 1, "active", 3.02, 1, "third_year", "Third-year student who passed a course after an earlier failed attempt."),
    ("SYN-IOT-005", "iot_big_data", 2023, 4, 2, "active", 3.44, 1, "near_graduation", "Final-year student close to graduation, currently taking the second semester of level four."),
    ("SYN-IOT-006", "iot_big_data", 2022, None, None, "graduated", 3.21, 1, "graduated", "Synthetic graduate with all study-plan placements recorded as passed."),
]

STUDENT_NAMES = {
    "SYN-DS-001": ("Ahmed Mohamed", "أحمد محمد"),
    "SYN-DS-002": ("Ahmed Hassan", "أحمد حسن"),
    "SYN-DS-003": ("Mohamed Salah", "محمد صلاح"),
    "SYN-DS-004": ("Omar Mostafa", "عمر مصطفى"),
    "SYN-DS-005": ("Youssef Ali", "يوسف علي"),
    "SYN-DS-006": ("Salma Mahmoud", "سلمى محمود"),
    "SYN-DS-007": ("Mariam Khaled", "مريم خالد"),
    "SYN-MI-001": ("Abdelrahman Tarek", "عبدالرحمن طارق"),
    "SYN-MI-002": ("Nour Eldin Samir", "نور الدين سمير"),
    "SYN-MI-003": ("Amr Ashraf", "عمرو أشرف"),
    "SYN-MI-004": ("Farida Hany", "فريدة هاني"),
    "SYN-MI-005": ("Mahmoud Yasser", "محمود ياسر"),
    "SYN-MI-006": ("Yasmin Adel", "ياسمين عادل"),
    "SYN-MI-007": ("Karim Ehab", "كريم إيهاب"),
    "SYN-IOT-001": ("Hossam Gamal", "حسام جمال"),
    "SYN-IOT-002": ("Aya Mohamed", "آية محمد"),
    "SYN-IOT-003": ("Mostafa Ibrahim", "مصطفى إبراهيم"),
    "SYN-IOT-004": ("Nada Ahmed", "ندى أحمد"),
    "SYN-IOT-005": ("Ziad Sherif", "زياد شريف"),
    "SYN-IOT-006": ("Rana Emad", "رنا عماد"),
}

INITIAL_PASSWORD_ITERATIONS = 310_000

GRADE_POINTS = {
    "A": 4.0,
    "A-": 3.7,
    "B+": 3.3,
    "B": 3.0,
    "B-": 2.7,
    "C+": 2.3,
    "C": 2.0,
    "D": 1.0,
    "F": 0.0,
}
PASSING_GRADES = ("A", "B+", "B", "A-", "B-", "C+", "C", "D")


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8-sig") as handle:
        return json.load(handle)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _is_elective_slot(code: str, name_en: str | None, name_ar: str | None) -> bool:
    text = f"{name_en or ''} {name_ar or ''}".casefold()
    return "elective" in text or any(word in text for word in ("اختياري", "اختيارى", "إختيارى"))


def _number(value: Any) -> Any:
    # Keep the JSON number's integer/float type and preserve NULLs.
    return value


def _term(enrollment_year: int, level_no: int, semester_no: int) -> str:
    start_year = enrollment_year + level_no - 1
    return f"{start_year}/{start_year + 1} Level {level_no} Semester {semester_no} (synthetic)"


def _add_issue(
    connection: sqlite3.Connection,
    program_id: str | None,
    category: str,
    severity: str,
    source_file_name: str,
    source_locator: str,
    summary: str,
    details: Any,
) -> None:
    connection.execute(
        "INSERT INTO data_quality_issues(program_id, category, severity, source_file_name, source_locator, summary, details_json) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (program_id, category, severity, source_file_name, source_locator, summary, _json(details)),
    )


def _relation_code(value: Any) -> str | None:
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        for key in ("code", "course_code", "course", "id"):
            candidate = value.get(key)
            if isinstance(candidate, str):
                return candidate
    return None


def _insert_source_file(
    connection: sqlite3.Connection, path: Path, source_type: str
) -> int:
    cursor = connection.execute(
        "INSERT INTO source_files(file_name, source_type, sha256, source_json_bytes) VALUES (?, ?, ?, ?)",
        (path.name, source_type, _sha256(path), path.stat().st_size),
    )
    return int(cursor.lastrowid)


def _import_official_data(
    connection: sqlite3.Connection, source_dir: Path
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, int]], int]:
    catalogs: dict[str, dict[str, Any]] = {}
    course_ids: dict[str, dict[str, int]] = {}
    source_file_ids: dict[str, int] = {}

    for program_id, file_name in PROGRAM_FILES.items():
        path = source_dir / file_name
        if not path.is_file():
            raise FileNotFoundError(f"Required source JSON not found: {path}")
        source_file_ids[file_name] = _insert_source_file(connection, path, "official_course_catalog")
        catalogs[program_id] = _read_json(path)
        course_ids[program_id] = {}

    plans_path = source_dir / "study_plans.json"
    if not plans_path.is_file():
        raise FileNotFoundError(f"Required source JSON not found: {plans_path}")
    plans_source_id = _insert_source_file(connection, plans_path, "official_study_plans")
    plan_document = _read_json(plans_path)

    group_ids: dict[str, dict[str, int]] = {}
    for program_id, catalog in catalogs.items():
        program = catalog["program"]
        cursor = connection.execute(
            """INSERT INTO programs(
                program_id,name_en,name_ar,faculty_en,faculty_ar,university_en,university_ar,
                source_pdf_name,source_page_count,source_file_id,source_json
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
            (
                program_id,
                program.get("name_en"),
                program.get("name_ar"),
                program.get("faculty_en"),
                program.get("faculty_ar"),
                program.get("university_en"),
                program.get("university_ar"),
                program.get("source_file"),
                program.get("page_count"),
                source_file_ids[PROGRAM_FILES[program_id]],
                _json(program),
            ),
        )
        del cursor

        group_ids[program_id] = {}
        for group in catalog.get("requirement_groups", []):
            cursor = connection.execute(
                """INSERT INTO requirement_groups(
                    program_id,source_group_id,title_en,title_ar,total_credit_hours_as_printed,
                    notes_en,notes_ar,source_json
                ) VALUES(?,?,?,?,?,?,?,?)""",
                (
                    program_id,
                    str(group["id"]),
                    group.get("title_en"),
                    group.get("title_ar"),
                    _number(group.get("total_credit_hours_as_printed")),
                    group.get("notes_en"),
                    group.get("notes_ar"),
                    _json(group),
                ),
            )
            group_ids[program_id][str(group["id"])] = int(cursor.lastrowid)

    # Course rows can reference their program-scoped requirement group.
    for program_id, catalog in catalogs.items():
        source_file_id = source_file_ids[PROGRAM_FILES[program_id]]
        group_codes = set(group_ids[program_id])
        for course in catalog.get("courses", []):
            source_group = course.get("requirement_group_id")
            if source_group is not None and str(source_group) not in group_codes:
                _add_issue(
                    connection,
                    program_id,
                    "unknown_requirement_group",
                    "unresolved",
                    PROGRAM_FILES[program_id],
                    f"course:{course.get('code')}",
                    "The catalog course references a requirement group that is not present in the source catalog.",
                    {"course_requirement_group_id": source_group},
                )
                source_group = None
            cursor = connection.execute(
                """INSERT INTO courses(
                    program_id,course_code,name_en,name_ar,credit_hours,lecture_hours,
                    lab_or_tutorial_hours,course_type,requirement_group_source_id,
                    prerequisite_text_as_printed,description_en,description_ar,
                    source_pages_json,source_file_id,source_json
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    program_id,
                    course["code"],
                    course.get("name_en"),
                    course.get("name_ar"),
                    _number(course.get("credit_hours")),
                    _number(course.get("lecture_hours")),
                    _number(course.get("lab_or_tutorial_hours")),
                    course.get("course_type"),
                    str(source_group) if source_group is not None else None,
                    course.get("prerequisite_text_as_printed"),
                    course.get("description_en"),
                    course.get("description_ar"),
                    _json(course.get("pages", [])),
                    source_file_id,
                    _json(course),
                ),
            )
            course_id = int(cursor.lastrowid)
            if course["code"] in course_ids[program_id]:
                raise ValueError(f"Duplicate catalog course code {program_id}:{course['code']}")
            course_ids[program_id][course["code"]] = course_id

    # Preserve requirement-group course ordering, including unlinked source codes.
    for program_id, catalog in catalogs.items():
        code_ids = course_ids[program_id]
        for group in catalog.get("requirement_groups", []):
            group_id = group_ids[program_id][str(group["id"])]
            for position, code in enumerate(group.get("course_codes", []), 1):
                course_id = code_ids.get(code)
                connection.execute(
                    "INSERT INTO requirement_group_courses(requirement_group_id,position_no,source_course_code,course_id,source_json) VALUES(?,?,?,?,?)",
                    (group_id, position, code, course_id, _json(code)),
                )
                if course_id is None:
                    _add_issue(
                        connection,
                        program_id,
                        "requirement_group_course_missing_from_catalog",
                        "warning",
                        PROGRAM_FILES[program_id],
                        f"requirement_group:{group['id']}:{position}",
                        "A requirement group lists a course code that has no matching catalog course row.",
                        {"course_code": code},
                    )

    # Normalize prerequisite/corequisite lists while retaining each original value.
    for program_id, catalog in catalogs.items():
        code_ids = course_ids[program_id]
        source_file = PROGRAM_FILES[program_id]
        for course in catalog.get("courses", []):
            course_id = code_ids[course["code"]]
            for relation_type, field in (("prerequisite", "prerequisites"), ("corequisite", "corequisites")):
                for position, value in enumerate(course.get(field, []) or [], 1):
                    code = _relation_code(value)
                    related_id = code_ids.get(code) if code else None
                    connection.execute(
                        """INSERT INTO course_relations(
                            course_id,relation_type,position_no,related_course_code,related_course_id,relation_value_json
                        ) VALUES(?,?,?,?,?,?)""",
                        (course_id, relation_type, position, code, related_id, _json(value)),
                    )
                    if code and related_id is None:
                        _add_issue(
                            connection,
                            program_id,
                            f"unmatched_{relation_type}",
                            "warning",
                            source_file,
                            f"course:{course['code']}:{relation_type}:{position}",
                            f"A {relation_type} code does not match a course in this program catalog; the printed value is preserved.",
                            {"related_course_code": code, "source_value": value},
                        )

    # Program notes and extraction notes retain their source ordering and payloads.
    for program_id, catalog in catalogs.items():
        source_file_id = source_file_ids[PROGRAM_FILES[program_id]]
        for position, note in enumerate(catalog.get("program_notes", []) or [], 1):
            connection.execute(
                """INSERT INTO program_notes(
                    program_id,position_no,page_number,section_en,section_ar,text_en,text_ar,source_json
                ) VALUES(?,?,?,?,?,?,?,?)""",
                (
                    program_id,
                    position,
                    note.get("page"),
                    note.get("section_en"),
                    note.get("section_ar"),
                    note.get("text_en"),
                    note.get("text_ar"),
                    _json(note),
                ),
            )
        for position, note in enumerate(catalog.get("extraction_notes", []) or [], 1):
            connection.execute(
                """INSERT INTO extraction_notes(
                    program_id,source_file_id,position_no,page_number,item,note,source_json
                ) VALUES(?,?,?,?,?,?,?)""",
                (program_id, source_file_id, position, note.get("page"), note.get("item"), note.get("note"), _json(note)),
            )

    plan_rows: dict[str, dict[tuple[int, int], list[dict[str, Any]]]] = {}
    placement_ids: dict[str, dict[tuple[int, int, int], int]] = {}
    for program_id in PROGRAM_FILES:
        program_plans = plan_document[program_id]["study_plan"]
        plan_rows[program_id] = {}
        placement_ids[program_id] = {}
        code_ids = course_ids[program_id]
        catalog_map = {row["code"]: row for row in catalogs[program_id].get("courses", [])}
        for level_no, level in enumerate(program_plans, 1):
            for semester_no, semester in enumerate(level.get("semesters", []), 1):
                plan_source = {"level": level, "semester": semester}
                cursor = connection.execute(
                    """INSERT INTO study_plans(
                        program_id,level_no,semester_no,level_name_en,level_name_ar,
                        semester_name_en,semester_name_ar,source_file_id,source_json
                    ) VALUES(?,?,?,?,?,?,?,?,?)""",
                    (
                        program_id,
                        level_no,
                        semester_no,
                        level.get("level_en"),
                        level.get("level_ar"),
                        semester.get("semester_en"),
                        semester.get("semester_ar"),
                        plans_source_id,
                        _json(plan_source),
                    ),
                )
                plan_id = int(cursor.lastrowid)
                key = (level_no, semester_no)
                plan_rows[program_id][key] = []
                for position, placement in enumerate(semester.get("courses", []), 1):
                    code = placement["code"]
                    mapped_course_id = code_ids.get(code)
                    name_en = placement.get("name_en")
                    name_ar = placement.get("name_ar")
                    elective = _is_elective_slot(code, name_en, name_ar)
                    exact_placeholder = code in {"XXXX", "XXXXX"}
                    placeholder = exact_placeholder or (
                        mapped_course_id is None and "X" in code and elective
                    )
                    if mapped_course_id is None and elective:
                        display_name_en = "University-Assigned Elective"
                    elif exact_placeholder:
                        display_name_en = "University-Assigned Course"
                    else:
                        display_name_en = name_en
                    cursor = connection.execute(
                        """INSERT INTO study_plan_placements(
                            study_plan_id,position_no,course_id,source_course_code,source_name_en,source_name_ar,
                            source_credit_hours,display_name_en,display_name_ar,is_placeholder,is_elective_slot,
                            source_file_id,source_json
                        ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (
                            plan_id,
                            position,
                            mapped_course_id,
                            code,
                            name_en,
                            name_ar,
                            _number(placement.get("credit_hours")),
                            display_name_en,
                            name_ar,
                            int(placeholder),
                            int(elective),
                            plans_source_id,
                            _json(placement),
                        ),
                    )
                    placement_id = int(cursor.lastrowid)
                    placement_ids[program_id][(level_no, semester_no, position)] = placement_id
                    normalized = dict(placement)
                    normalized.update(
                        {
                            "placement_id": placement_id,
                            "position_no": position,
                            "course_id": mapped_course_id,
                            "is_placeholder": bool(placeholder),
                            "is_elective_slot": bool(elective),
                        }
                    )
                    plan_rows[program_id][key].append(normalized)

                    catalog_course = catalog_map.get(code)
                    if catalog_course is None and not placeholder:
                        _add_issue(
                            connection,
                            program_id,
                            "study_plan_course_missing_from_catalog",
                            "unresolved",
                            "study_plans.json",
                            f"{program_id}:level_{level_no}:semester_{semester_no}:position_{position}",
                            "The study plan names a non-elective course code that has no matching course in this program's catalog. The study-plan entry is retained without an invented course row.",
                            {"course": placement},
                        )
                    elif catalog_course is not None:
                        differing = {}
                        for field in ("name_en", "name_ar", "credit_hours"):
                            plan_value = placement.get(field)
                            catalog_value = catalog_course.get(field)
                            if plan_value != catalog_value:
                                differing[field] = {"study_plan": plan_value, "catalog": catalog_value}
                        if differing:
                            credit_conflict = "credit_hours" in differing
                            _add_issue(
                                connection,
                                program_id,
                                "study_plan_catalog_value_difference",
                                "warning" if credit_conflict else "info",
                                "study_plans.json",
                                f"{program_id}:level_{level_no}:semester_{semester_no}:position_{position}",
                                "Study-plan and catalog values differ; both source values are preserved.",
                                {"course_code": code, "differences": differing},
                            )

    connection.execute(
        "INSERT INTO database_metadata(metadata_key,metadata_value) VALUES(?,?)",
        ("database_name", "SEMSTER University Academic Records"),
    )
    connection.execute(
        "INSERT INTO database_metadata(metadata_key,metadata_value) VALUES(?,?)",
        ("academic_source_data", "Official course catalogs and study plans copied into database/source_data"),
    )
    connection.execute(
        "INSERT INTO database_metadata(metadata_key,metadata_value) VALUES(?,?)",
        ("student_data_classification", "All 20 student records, attempts, grades, GPAs and enrollments are synthetic test data."),
    )
    connection.execute(
        "INSERT INTO database_metadata(metadata_key,metadata_value) VALUES(?,?)",
        ("gpa_note", "Synthetic 4.0-scale fixture values; no official GPA formula was supplied."),
    )
    connection.execute(
        "INSERT INTO database_metadata(metadata_key,metadata_value) VALUES(?,?)",
        ("student_login_note", "Each synthetic student's initial password equals their student ID and must be changed after first login; only a salted password hash is stored."),
    )
    connection.execute(
        "INSERT INTO database_metadata(metadata_key,metadata_value) VALUES(?,?)",
        ("placeholder_note", "Source codes are preserved in study_plan_placements.source_course_code; assigned elective display names do not create official courses."),
    )
    return catalogs, plan_rows, plans_source_id


def _grade_for(student_number: int, placement_id: int) -> str:
    grades = ("A", "B+", "B", "A-", "C+", "B-", "C", "A")
    return grades[(student_number * 17 + placement_id * 7) % len(grades)]


def _previous_semester_placements(
    program_rows: dict[tuple[int, int], list[dict[str, Any]]], current_level: int, current_semester: int
) -> list[tuple[int, int, dict[str, Any]]]:
    result = []
    for (level_no, semester_no), placements in program_rows.items():
        if (level_no, semester_no) < (current_level, current_semester):
            result.extend((level_no, semester_no, row) for row in placements)
    return result


def _all_program_placements(
    program_rows: dict[tuple[int, int], list[dict[str, Any]]]
) -> list[tuple[int, int, dict[str, Any]]]:
    return [
        (level_no, semester_no, row)
        for (level_no, semester_no), placements in program_rows.items()
        for row in placements
    ]


def _insert_students(
    connection: sqlite3.Connection,
    plan_rows: dict[str, dict[tuple[int, int], list[dict[str, Any]]]],
) -> None:
    for fixture_index, fixture in enumerate(STUDENT_FIXTURES, 1):
        (
            student_id,
            program_id,
            enrollment_year,
            current_level,
            current_semester,
            academic_status,
            gpa,
            last_level_completed,
            scenario_key,
            scenario_notes,
        ) = fixture
        display_name, display_name_ar = STUDENT_NAMES[student_id]
        graduation_year = enrollment_year + 4 if academic_status == "graduated" else None
        connection.execute(
            """INSERT INTO students(
                student_id,display_name,display_name_ar,program_id,enrollment_year,current_level,current_semester,
                last_level_completed,academic_status,gpa,gpa_scale,gpa_source,graduation_year,
                scenario_key,scenario_notes,data_classification
            ) VALUES(?,?,?,?,?,?,?,?,?,?,4.0,'synthetic_test_data',?,?,?,'synthetic_test_data')""",
            (
                student_id,
                display_name,
                display_name_ar,
                program_id,
                enrollment_year,
                current_level,
                current_semester,
                last_level_completed,
                academic_status,
                gpa,
                graduation_year,
                scenario_key,
                scenario_notes,
            ),
        )

        password_salt = secrets.token_bytes(16)
        password_hash = hashlib.pbkdf2_hmac(
            "sha256", student_id.encode("utf-8"), password_salt, INITIAL_PASSWORD_ITERATIONS
        )
        connection.execute(
            """INSERT INTO student_credentials(
                student_id,salt_hex,password_hash_hex,hash_iterations,must_change_password,
                updated_at_utc,data_classification
            ) VALUES(?,?,?,?,1,?,'synthetic_test_data')""",
            (
                student_id,
                password_salt.hex(),
                password_hash.hex(),
                INITIAL_PASSWORD_ITERATIONS,
                datetime.now(UTC).isoformat(),
            ),
        )

        rows = plan_rows[program_id]
        if academic_status == "graduated":
            completed = _all_program_placements(rows)
            active_placements: list[tuple[int, int, dict[str, Any]]] = []
        else:
            assert current_level is not None and current_semester is not None
            completed = _previous_semester_placements(rows, current_level, current_semester)
            active_placements = [
                (current_level, current_semester, row)
                for row in rows.get((current_level, current_semester), [])
            ]

        should_retake_pass = scenario_key in {"passed_with_retake", "third_year"}
        should_retake_pending = scenario_key == "pending_retake"
        retake_target: tuple[int, int, dict[str, Any]] | None = None
        if (should_retake_pass or should_retake_pending) and completed:
            # Prefer an actual catalog-backed course for easy identification, but retain
            # plan-only slots as legitimate placement records when necessary.
            retake_target = next(
                (item for item in completed if item[2].get("course_id") is not None), completed[0]
            )

        for level_no, semester_no, placement in completed:
            placement_id = int(placement["placement_id"])
            term = _term(enrollment_year, level_no, semester_no)
            is_retake_target = retake_target is not None and placement_id == int(retake_target[2]["placement_id"])
            if is_retake_target:
                connection.execute(
                    """INSERT INTO student_course_attempts(
                        student_id,placement_id,attempt_number,academic_term,letter_grade,grade_points,outcome
                    ) VALUES(?,?,?,?,?,?,?)""",
                    (student_id, placement_id, 1, term, "F", 0.0, "failed"),
                )
                if should_retake_pass:
                    retake_term = f"{enrollment_year + level_no}/{enrollment_year + level_no + 1} Retake (synthetic)"
                    connection.execute(
                        """INSERT INTO student_course_attempts(
                            student_id,placement_id,attempt_number,academic_term,letter_grade,grade_points,outcome
                        ) VALUES(?,?,?,?,?,?,?)""",
                        (student_id, placement_id, 2, retake_term, "B", 3.0, "passed"),
                    )
                continue

            grade = _grade_for(fixture_index, placement_id)
            connection.execute(
                """INSERT INTO student_course_attempts(
                    student_id,placement_id,attempt_number,academic_term,letter_grade,grade_points,outcome
                ) VALUES(?,?,?,?,?,?,?)""",
                (student_id, placement_id, 1, term, grade, GRADE_POINTS[grade], "passed"),
            )

        if academic_status != "graduated":
            assert current_level is not None and current_semester is not None
            current_term = _term(enrollment_year, current_level, current_semester)
            for _, _, placement in active_placements:
                connection.execute(
                    """INSERT INTO current_student_enrollments(
                        student_id,placement_id,academic_term,is_retake
                    ) VALUES(?,?,?,0)""",
                    (student_id, placement["placement_id"], current_term),
                )
            if should_retake_pending and retake_target is not None:
                level_no, semester_no, placement = retake_target
                placement_id = int(placement["placement_id"])
                if not any(int(row["placement_id"]) == placement_id for _, _, row in active_placements):
                    connection.execute(
                        """INSERT INTO current_student_enrollments(
                            student_id,placement_id,academic_term,is_retake
                        ) VALUES(?,?,?,1)""",
                        (student_id, placement_id, current_term),
                    )


def _validate_build(connection: sqlite3.Connection) -> None:
    integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
    if integrity != "ok":
        raise sqlite3.DatabaseError(f"SQLite integrity check failed: {integrity}")
    foreign_key_issues = connection.execute("PRAGMA foreign_key_check").fetchall()
    if foreign_key_issues:
        raise sqlite3.IntegrityError(f"Foreign key check failed: {foreign_key_issues[:5]}")
    students = connection.execute("SELECT COUNT(*) FROM students").fetchone()[0]
    if students != 20:
        raise ValueError(f"Expected 20 synthetic students; found {students}")
    classified = connection.execute(
        "SELECT COUNT(*) FROM students WHERE data_classification='synthetic_test_data' AND gpa_source='synthetic_test_data'"
    ).fetchone()[0]
    if classified != 20:
        raise ValueError("Every fictional student and GPA must be labeled as synthetic test data.")
    credentials = connection.execute(
        "SELECT COUNT(*) FROM student_credentials WHERE must_change_password=1 AND data_classification='synthetic_test_data'"
    ).fetchone()[0]
    if credentials != 20:
        raise ValueError("Every test student must receive a forced-change initial password.")
    programs = connection.execute("SELECT COUNT(*) FROM programs").fetchone()[0]
    if programs != 3:
        raise ValueError(f"Expected 3 programs; found {programs}")


def _write_sql_dump(connection: sqlite3.Connection, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    with temporary.open("w", encoding="utf-8", newline="\n") as handle:
        for line in connection.iterdump():
            handle.write(line)
            handle.write("\n")
    temporary.replace(path)


def _build(source_dir: Path, db_path: Path, sql_path: Path) -> dict[str, int]:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_db = db_path.with_name(db_path.stem + ".building.sqlite3")
    if temporary_db.exists():
        temporary_db.unlink()
    try:
        connection = sqlite3.connect(temporary_db)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.executescript(SCHEMA)
        with connection:
            _, plan_rows, _ = _import_official_data(connection, source_dir)
            _insert_students(connection, plan_rows)
            connection.execute(
                "INSERT INTO database_metadata(metadata_key,metadata_value) VALUES(?,?)",
                ("built_at_utc", datetime.now(UTC).isoformat()),
            )
        _validate_build(connection)
        counts = {
            table: int(connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
            for table in (
                "programs",
                "courses",
                "study_plans",
                "study_plan_placements",
                "students",
                "student_credentials",
                "student_course_attempts",
                "current_student_enrollments",
                "data_quality_issues",
            )
        }
        _write_sql_dump(connection, sql_path)
        connection.close()
        temporary_db.replace(db_path)
        return counts
    except Exception:
        try:
            connection.close()  # type: ignore[possibly-undefined]
        except Exception:
            pass
        if temporary_db.exists():
            temporary_db.unlink()
        raise


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", type=Path, default=DATABASE_DIR / "source_data")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--sql", type=Path, default=DEFAULT_SQL)
    args = parser.parse_args()
    source_dir = args.source_dir.expanduser().resolve()
    db_path = args.db.expanduser().resolve()
    sql_path = args.sql.expanduser().resolve()
    counts = _build(source_dir, db_path, sql_path)
    print(f"Built SQLite database: {db_path}")
    print(f"Wrote SQL dump: {sql_path}")
    for table, count in counts.items():
        print(f"{table}: {count}")
    print("Synthetic students: 20; GPA values, grades, attempts, and enrollments are explicitly marked synthetic.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
