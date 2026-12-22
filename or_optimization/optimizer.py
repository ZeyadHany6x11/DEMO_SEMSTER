"""Course-plan optimization for the SEMSTER academic assistant."""

from __future__ import annotations

import json
import re
import sqlite3
import time
import unicodedata
from pathlib import Path
from typing import Any

from ortools.sat.python import cp_model


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATABASE = PROJECT_ROOT / "database" / "university_academic_records.db"

PROGRAM_LABELS = {
    "data_science": "Data Science",
    "machine_intelligence": "Machine Intelligence",
    "iot_big_data": "IoT and Big Data Analytics",
}


def _connect(database_path: str | Path = DEFAULT_DATABASE) -> sqlite3.Connection:
    path = Path(database_path)
    if not path.exists():
        raise FileNotFoundError(
            f"Academic database not found at {path}. Build it with "
            "py -3.12 database\\build_university_database.py from the project root."
        )
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    return connection


def list_programs(database_path: str | Path = DEFAULT_DATABASE) -> list[dict[str, str]]:
    with _connect(database_path) as connection:
        rows = connection.execute(
            "SELECT DISTINCT program_id FROM students ORDER BY program_id"
        ).fetchall()
    return [
        {"id": row["program_id"], "label": PROGRAM_LABELS.get(row["program_id"], row["program_id"])}
        for row in rows
    ]


def list_students(
    program_id: str | None = None, database_path: str | Path = DEFAULT_DATABASE
) -> list[dict[str, Any]]:
    with _connect(database_path) as connection:
        query = """
            SELECT student_id, display_name, program_id, current_level,
                   current_semester, academic_status, scenario_key, scenario_notes
            FROM students WHERE current_level IS NOT NULL
        """
        if program_id:
            rows = connection.execute(
                query + " AND program_id = ? ORDER BY current_level, current_semester, student_id",
                (program_id,),
            ).fetchall()
        else:
            rows = connection.execute(
                query + " ORDER BY program_id, current_level, current_semester, student_id"
            ).fetchall()
    return [dict(row) for row in rows]


def _normalize_name(value: str | None) -> str:
    if not value:
        return ""
    normalized = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "", normalized.lower())


def _read_student_data(
    student_id: str, database_path: str | Path
) -> tuple[dict[str, Any], list[dict[str, Any]], dict[int, dict[str, Any]], set[int]]:
    with _connect(database_path) as connection:
        student_row = connection.execute(
            """
            SELECT student_id, display_name, program_id, current_level,
                   current_semester, academic_status, scenario_key, scenario_notes
            FROM students WHERE student_id = ?
            """,
            (student_id,),
        ).fetchone()
        if student_row is None:
            raise ValueError(f"Student record {student_id} was not found.")
        student = dict(student_row)

        placement_rows = connection.execute(
            """
            SELECT p.placement_id, p.position_no, p.source_course_code,
                   p.source_credit_hours, p.display_name_en, p.source_name_en,
                   p.is_placeholder, p.is_elective_slot, p.course_id,
                   sp.level_no, sp.semester_no,
                   c.course_code AS catalog_code, c.name_en AS catalog_name,
                   c.credit_hours AS catalog_credits
            FROM study_plans AS sp
            JOIN study_plan_placements AS p USING (study_plan_id)
            LEFT JOIN courses AS c ON c.course_id = p.course_id
            WHERE sp.program_id = ?
            ORDER BY sp.level_no, sp.semester_no, p.position_no
            """,
            (student["program_id"],),
        ).fetchall()
        placements: list[dict[str, Any]] = []
        for row in placement_rows:
            item = dict(row)
            item["placement_id"] = int(item["placement_id"])
            item["course_id"] = int(item["course_id"]) if item["course_id"] is not None else None
            item["credits"] = int(
                item["source_credit_hours"]
                if item["source_credit_hours"] is not None
                else item["catalog_credits"] or 0
            )
            item["code"] = item["source_course_code"] or item["catalog_code"] or "UNLISTED"
            item["course_name"] = (
                item["display_name_en"]
                or item["catalog_name"]
                or item["source_name_en"]
                or "Unlisted course"
            )
            item["season"] = int(item["semester_no"]) if item["semester_no"] is not None else None
            item["schedulable"] = item["course_id"] is not None and not bool(item["is_placeholder"])
            placements.append(item)

        attempt_rows = connection.execute(
            """
            SELECT placement_id, attempt_number, outcome
            FROM student_course_attempts
            WHERE student_id = ?
            ORDER BY attempt_number
            """,
            (student_id,),
        ).fetchall()
        attempts: dict[int, dict[str, Any]] = {}
        for row in attempt_rows:
            attempts[int(row["placement_id"])] = dict(row)

        current_rows = connection.execute(
            "SELECT placement_id FROM current_student_enrollments WHERE student_id = ?",
            (student_id,),
        ).fetchall()
        in_progress = {int(row["placement_id"]) for row in current_rows}

    return student, placements, attempts, in_progress


def _course_relations(
    program_id: str, database_path: str | Path
) -> tuple[list[dict[str, Any]], dict[int, dict[str, Any]]]:
    with _connect(database_path) as connection:
        courses = connection.execute(
            "SELECT course_id, course_code, name_en FROM courses WHERE program_id = ?",
            (program_id,),
        ).fetchall()
        relations = connection.execute(
            """
            SELECT target.course_id AS target_course_id,
                   target.course_code AS target_code,
                   relation.relation_type, relation.related_course_code,
                   relation.related_course_id, relation.relation_value_json
            FROM course_relations AS relation
            JOIN courses AS target ON target.course_id = relation.course_id
            WHERE target.program_id = ?
            ORDER BY target.course_code, relation.position_no
            """,
            (program_id,),
        ).fetchall()

    by_code: dict[str, dict[str, Any]] = {}
    by_name: dict[str, list[dict[str, Any]]] = {}
    for row in courses:
        course = dict(row)
        by_code[course["course_code"]] = course
        key = _normalize_name(course["name_en"])
        if key:
            by_name.setdefault(key, []).append(course)

    normalized_relations: list[dict[str, Any]] = []
    for row in relations:
        relation = dict(row)
        related_code = relation["related_course_code"]
        related_name = None
        if relation["relation_value_json"]:
            try:
                source_value = json.loads(relation["relation_value_json"])
            except (TypeError, json.JSONDecodeError):
                source_value = {}
            related_code = related_code or source_value.get("code")
            related_name = source_value.get("name_en")

        related_course = by_code.get(related_code) if related_code else None
        if related_course is None and related_name:
            matches = by_name.get(_normalize_name(related_name), [])
            if len(matches) == 1:
                related_course = matches[0]
                related_code = related_course["course_code"]

        relation["resolved_code"] = related_code
        relation["resolved_course_id"] = (
            int(related_course["course_id"]) if related_course is not None else None
        )
        relation["related_name"] = related_name
        normalized_relations.append(relation)

    return normalized_relations, by_code


def _season_for_term(first_semester: int, term_number: int) -> int:
    return ((first_semester - 1 + term_number - 1) % 2) + 1


def _term_label(first_semester: int, term_number: int) -> str:
    season = _season_for_term(first_semester, term_number)
    year_offset = (first_semester - 1 + term_number - 1) // 2
    year_label = "Upcoming academic year" if year_offset == 0 else f"Academic year +{year_offset}"
    season_label = "First semester" if season == 1 else "Second semester"
    return f"Term {term_number} · {season_label} · {year_label}"


def _new_solver(time_limit_seconds: float) -> cp_model.CpSolver:
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit_seconds
    solver.parameters.num_search_workers = 8
    return solver


def optimize_study_plan(
    student_id: str,
    max_credits: int = 18,
    horizon: int = 10,
    first_semester: int = 1,
    database_path: str | Path = DEFAULT_DATABASE,
    time_limit_seconds: float = 8.0,
) -> dict[str, Any]:
    """Schedule all open catalog-backed plan placements with a CP-SAT model."""
    if max_credits < 1:
        raise ValueError("The credit-hour limit must be positive.")
    if horizon < 1:
        raise ValueError("The planning horizon must contain at least one semester.")
    if first_semester not in (1, 2):
        raise ValueError("The first upcoming term must be semester 1 or semester 2.")

    student, placements, attempts, in_progress = _read_student_data(student_id, database_path)
    relations, _ = _course_relations(student["program_id"], database_path)

    completed = {
        placement_id
        for placement_id, attempt in attempts.items()
        if attempt["outcome"] == "passed"
    }
    pending_unmodeled = [
        item
        for item in placements
        if item["placement_id"] not in completed
        and item["placement_id"] not in in_progress
        and not item["schedulable"]
    ]
    pending = [
        dict(item)
        for item in placements
        if item["placement_id"] not in completed
        and item["placement_id"] not in in_progress
        and item["schedulable"]
    ]
    unmodeled_slots = [
        {
            "Course code": item["code"],
            "Course": item["course_name"],
            "Credits": item["credits"],
            "Source level": item["level_no"],
            "Source semester": item["semester_no"],
        }
        for item in pending_unmodeled
    ]

    if not pending:
        return {
            "status": "ALREADY_COMPLETE",
            "student": student,
            "program_label": PROGRAM_LABELS.get(student["program_id"], student["program_id"]),
            "courses": [],
            "terms": [],
            "pending_count": 0,
            "completed_count": len(completed),
            "in_progress_count": len(in_progress),
            "pending_credits": 0,
            "unmodeled_count": len(pending_unmodeled),
            "unmodeled_slots": unmodeled_slots,
            "warnings": [],
            "elapsed_seconds": 0.0,
            "makespan": 0,
            "balance_score": 0,
            "retake_delay_score": 0,
            "used_horizon": horizon,
        }

    pending_ids = {item["placement_id"] for item in pending}
    course_slots_by_course_id: dict[int, list[dict[str, Any]]] = {}
    slots_by_code: dict[str, list[dict[str, Any]]] = {}
    for item in placements:
        if item["course_id"] is not None:
            course_slots_by_course_id.setdefault(item["course_id"], []).append(item)
        slots_by_code.setdefault(item["code"], []).append(item)
    for group in course_slots_by_course_id.values():
        group.sort(key=lambda item: (item["level_no"], item["semester_no"], item["position_no"]))
    for group in slots_by_code.values():
        group.sort(key=lambda item: (item["level_no"], item["semester_no"], item["position_no"]))

    relation_rules: list[tuple[str, int, int, str]] = []
    warnings: list[str] = []
    unresolved_rules: set[tuple[str, str]] = set()
    for relation in relations:
        targets = course_slots_by_course_id.get(int(relation["target_course_id"]), [])
        active_targets = [item for item in targets if item["placement_id"] in pending_ids]
        if not active_targets:
            continue

        relation_type = str(relation["relation_type"] or "").lower()
        if relation_type not in {"prerequisite", "prereq", "corequisite", "co-requisite", "coreq"}:
            continue

        related_code = relation["resolved_code"]
        related_name = relation["related_name"]
        related_slots = slots_by_code.get(related_code, []) if related_code else []
        if not related_slots:
            for active_target in active_targets:
                unresolved_rules.add(
                    (
                        active_target["code"],
                        related_code or related_name or "Unnamed source prerequisite",
                    )
                )
            continue

        relevant_slots = [
            item for item in related_slots if item["placement_id"] not in {t["placement_id"] for t in active_targets}
        ]
        if not relevant_slots:
            continue

        unsatisfied = [
            item
            for item in relevant_slots
            if item["placement_id"] not in completed and item["placement_id"] not in in_progress
        ]
        if not unsatisfied:
            continue
        predecessor = unsatisfied[-1]
        if predecessor["placement_id"] not in pending_ids:
            for active_target in active_targets:
                unresolved_rules.add((active_target["code"], predecessor["code"]))
            continue

        for active_target in active_targets:
            if relation_type in {"prerequisite", "prereq"}:
                rule_type = "prerequisite"
            else:
                rule_type = "corequisite"
            relation_rules.append(
                (
                    rule_type,
                    predecessor["placement_id"],
                    active_target["placement_id"],
                    predecessor["code"],
                )
            )

    for target_code, related_code in sorted(unresolved_rules):
        warnings.append(
            f"The source course relationship for {target_code} ({related_code}) could not be matched to a "
            "course slot in this study plan, so the optimizer could not enforce it."
        )

    model = cp_model.CpModel()
    assignment: dict[tuple[int, int], cp_model.IntVar] = {}
    term_vars: dict[int, cp_model.IntVar] = {}
    for item in pending:
        placement_id = item["placement_id"]
        choices: list[cp_model.IntVar] = []
        weighted_terms: list[cp_model.LinearExpr] = []
        for term in range(1, horizon + 1):
            variable = model.NewBoolVar(f"place_{placement_id}_term_{term}")
            assignment[(placement_id, term)] = variable
            choices.append(variable)
            weighted_terms.append(term * variable)
            if item["season"] is not None and _season_for_term(first_semester, term) != item["season"]:
                model.Add(variable == 0)
        model.AddExactlyOne(choices)
        term_var = model.NewIntVar(1, horizon, f"term_for_{placement_id}")
        model.Add(term_var == sum(weighted_terms))
        term_vars[placement_id] = term_var

    for term in range(1, horizon + 1):
        load = sum(
            item["credits"] * assignment[(item["placement_id"], term)]
            for item in pending
        )
        model.Add(load <= max_credits)

    # A student cannot take both halves of a catalog course in the same term.
    duplicate_groups = [
        group for group in course_slots_by_course_id.values()
        if len(group) > 1
    ]
    for group in duplicate_groups:
        for earlier, later in zip(group, group[1:]):
            earlier_id = earlier["placement_id"]
            later_id = later["placement_id"]
            if earlier_id in pending_ids and later_id in pending_ids:
                model.Add(term_vars[later_id] >= term_vars[earlier_id] + 1)

    unique_rules: set[tuple[str, int, int]] = set()
    for rule_type, predecessor_id, target_id, _ in relation_rules:
        rule_key = (rule_type, predecessor_id, target_id)
        if rule_key in unique_rules:
            continue
        unique_rules.add(rule_key)
        if rule_type == "prerequisite":
            model.Add(term_vars[target_id] >= term_vars[predecessor_id] + 1)
        else:
            model.Add(term_vars[target_id] == term_vars[predecessor_id])

    makespan = model.NewIntVar(1, horizon, "completion_semester")
    model.AddMaxEquality(makespan, list(term_vars.values()))
    model.Minimize(makespan)

    started_at = time.perf_counter()
    solver = _new_solver(time_limit_seconds)
    status = solver.Solve(model)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return {
            "status": solver.StatusName(status),
            "student": student,
            "program_label": PROGRAM_LABELS.get(student["program_id"], student["program_id"]),
            "courses": [],
            "terms": [],
            "pending_count": len(pending),
            "completed_count": len(completed),
            "in_progress_count": len(in_progress),
            "pending_credits": sum(item["credits"] for item in pending),
            "unmodeled_count": len(pending_unmodeled),
            "unmodeled_slots": unmodeled_slots,
            "warnings": warnings,
            "elapsed_seconds": round(time.perf_counter() - started_at, 2),
            "makespan": None,
            "balance_score": None,
            "retake_delay_score": None,
            "used_horizon": horizon,
        }

    optimal_makespan = solver.Value(makespan)
    schedule_solver = solver
    all_phases_optimal = status == cp_model.OPTIMAL
    retake_ids = [
        item["placement_id"]
        for item in pending
        if attempts.get(item["placement_id"], {}).get("outcome") == "failed"
    ]
    retake_expression = sum(term_vars[placement_id] for placement_id in retake_ids)
    retake_delay_score: int | None = None
    balance_expression = None
    balance_score: int | None = None

    if all_phases_optimal:
        model.Add(makespan == optimal_makespan)
        model.Minimize(retake_expression)
        retake_solver = _new_solver(time_limit_seconds)
        retake_status = retake_solver.Solve(model)
        if retake_status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            schedule_solver = retake_solver
            all_phases_optimal = retake_status == cp_model.OPTIMAL
            retake_delay_score = retake_solver.Value(retake_expression)

        if retake_status == cp_model.OPTIMAL:
            model.Add(retake_expression == retake_delay_score)
            total_credits = sum(item["credits"] for item in pending)
            deviations: list[cp_model.IntVar] = []
            for term in range(1, optimal_makespan + 1):
                load = sum(
                    item["credits"] * assignment[(item["placement_id"], term)]
                    for item in pending
                )
                deviation = model.NewIntVar(
                    0,
                    max(1, total_credits * optimal_makespan),
                    f"credit_balance_deviation_{term}",
                )
                model.Add(deviation >= optimal_makespan * load - total_credits)
                model.Add(deviation >= total_credits - optimal_makespan * load)
                deviations.append(deviation)
            balance_expression = sum(deviations)
            model.Minimize(balance_expression)
            balance_solver = _new_solver(time_limit_seconds)
            balance_status = balance_solver.Solve(model)
            if balance_status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
                schedule_solver = balance_solver
                all_phases_optimal = balance_status == cp_model.OPTIMAL
                balance_score = balance_solver.Value(balance_expression)

    selected_term_by_id = {
        item["placement_id"]: schedule_solver.Value(term_vars[item["placement_id"]])
        for item in pending
    }
    repeated_code_counts: dict[str, int] = {}
    for item in placements:
        repeated_code_counts[item["code"]] = repeated_code_counts.get(item["code"], 0) + 1

    course_results: list[dict[str, Any]] = []
    for item in pending:
        placement_id = item["placement_id"]
        term = selected_term_by_id[placement_id]
        failed_before = attempts.get(placement_id, {}).get("outcome") == "failed"
        title = item["course_name"]
        if repeated_code_counts.get(item["code"], 0) > 1:
            title = f"{title} · Level {item['level_no']} Semester {item['semester_no']}"
        course_results.append(
            {
                "placement_id": placement_id,
                "code": item["code"],
                "title": title,
                "credits": item["credits"],
                "term_number": term,
                "term_label": _term_label(first_semester, term),
                "source_level": item["level_no"],
                "source_semester": item["semester_no"],
                "retake": failed_before,
                "is_elective_slot": bool(item["is_elective_slot"]),
            }
        )
    course_results.sort(key=lambda item: (item["term_number"], item["source_level"], item["code"]))

    term_results: list[dict[str, Any]] = []
    for term in range(1, optimal_makespan + 1):
        term_courses = [item for item in course_results if item["term_number"] == term]
        term_results.append(
            {
                "number": term,
                "label": _term_label(first_semester, term),
                "season": _season_for_term(first_semester, term),
                "credits": sum(item["credits"] for item in term_courses),
                "courses": term_courses,
            }
        )

    warnings.extend(
        [
            f"{len(pending_unmodeled)} unfinished plan slot(s) have no catalog match and were left out. "
            "Check elective and placeholder choices with an academic adviser."
        ]
        if pending_unmodeled
        else []
    )
    if in_progress:
        warnings.append(
            "Courses marked in progress were treated as completed before the first planned term. "
            "The schedule assumes the student passes them."
        )

    return {
        "status": "OPTIMAL" if all_phases_optimal else "FEASIBLE",
        "student": student,
        "program_label": PROGRAM_LABELS.get(student["program_id"], student["program_id"]),
        "courses": course_results,
        "terms": term_results,
        "pending_count": len(course_results),
        "completed_count": len(completed),
        "in_progress_count": len(in_progress),
        "pending_credits": sum(item["credits"] for item in pending),
        "unmodeled_count": len(pending_unmodeled),
        "unmodeled_slots": unmodeled_slots,
        "warnings": warnings,
        "elapsed_seconds": round(time.perf_counter() - started_at, 2),
        "makespan": optimal_makespan,
        "balance_score": balance_score,
        "retake_delay_score": retake_delay_score,
        "used_horizon": horizon,
        "max_credits": max_credits,
        "first_semester": first_semester,
    }
