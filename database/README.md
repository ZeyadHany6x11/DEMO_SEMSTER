# Academic records database

This directory contains the Python builder, the four source JSON files, a populated SQLite database, and a SQL dump. The builder uses Python's standard library, including `sqlite3`; it does not require another database package.

## Build or rebuild

From the SEMSTER project directory in PowerShell:

```powershell
py -3.12 database\build_university_database.py
```

The command creates or replaces:

- `database\university_academic_records.db`
- `database\university_academic_records.sql`

To point at another copy of the source JSON files or choose another output path:

```powershell
py -3.12 database\build_university_database.py `
  --source-dir "D:\path\to\source_data" `
  --db "D:\path\to\university_academic_records.db" `
  --sql "D:\path\to\university_academic_records.sql"
```

To open the populated database with Python:

```powershell
py -3.12 -c "import sqlite3; c=sqlite3.connect('database/university_academic_records.db'); print(c.execute('SELECT program_id, name_en FROM programs').fetchall()); c.close()"
```

The SQL dump is also self-contained and can initialize a new SQLite database:

```powershell
sqlite3 database\copy.db ".read database\university_academic_records.sql"
```

## Schema

The database separates program-scoped course catalogs from semester placements. A placement has its own ID and position, so a course code can occur more than once in a study plan. A plan slot with no catalog course remains a placement with its original source code and source names; the builder does not invent a catalog course for it.

| Table | Contents |
| --- | --- |
| `programs` | The three program identities and source PDF metadata |
| `courses` | Catalog course details, scoped to a program |
| `requirement_groups`, `requirement_group_courses` | Program requirements and their ordered course-code memberships |
| `course_relations` | Normalized prerequisite and corequisite values, with the source values retained |
| `program_notes`, `extraction_notes` | Notes and extraction observations supplied with the catalogs |
| `study_plans`, `study_plan_placements` | Semester plan structure and ordered course slots |
| `students` | Twenty fictional records, distributed 7 Data Science, 7 Machine Intelligence, and 6 IoT & Big Data Analytics |
| `student_credentials` | Salted password hashes and forced first-login password change state |
| `student_course_attempts` | Synthetic grades, outcomes, terms, and retake histories |
| `current_student_enrollments` | Synthetic current-term enrollments, including pending retakes |
| `source_files`, `database_metadata` | Source names, SHA-256 hashes, database notes, and classifications |
| `data_quality_issues` | Catalog/plan differences and unmatched source records |

Student display names include examples such as Ahmed Mohamed, Ahmed Hassan, and Mohamed Salah. These are synthetic fixtures, not real student records. Every student, GPA, grade, attempt, and enrollment is marked `synthetic_test_data`. The listed GPA values use a synthetic 4.0 scale because the source files do not specify an official GPA calculation method. They must not be treated as official academic results.

## Student login and dashboard

Each fixture account's initial username and password are both its student ID. For example, sign in with `SYN-DS-004` as the username and `SYN-DS-004` as the password. On first sign-in the portal requires a new password of at least 8 characters before opening the academic dashboard. Initial passwords are stored as salted PBKDF2 hashes; the database does not store the plaintext IDs as passwords. A successful password update replaces the initial password. Re-running the builder resets these synthetic accounts to their initial ID passwords.

All fixture IDs follow these ranges: `SYN-DS-001`–`SYN-DS-007`, `SYN-MI-001`–`SYN-MI-007`, and `SYN-IOT-001`–`SYN-IOT-006`.

Useful accounts to try:

| Student ID | Dashboard scenario |
| --- | --- |
| `SYN-DS-001` | First-year student, no GPA recorded yet |
| `SYN-DS-004` | Academic probation and a course currently being retaken |
| `SYN-MI-007` | Graduated student |
| `SYN-IOT-003` | Academic probation with a pending retake |

The FastAPI backend keeps short-lived bearer sessions in memory. Student detail endpoints require a valid session and only return the signed-in student's record. The sample accounts are for local project testing, not production identity management.

For a source code of `XXXX` or `XXXXX`, the plan placement keeps the original code in `source_course_code`. An elective slot displays `University-Assigned Elective`; a non-elective placeholder displays `University-Assigned Course`. Other X-pattern codes are also retained exactly and are not turned into catalog courses. The original English and Arabic plan names remain in `source_name_en` and `source_name_ar`.

## Example queries

Set `:student_id` to a fixture ID such as `SYN-DS-004` in a SQLite client.

### GPA and status

```sql
SELECT student_id, program_id, academic_status, current_level, current_semester,
       gpa, gpa_scale, data_classification
FROM students
WHERE student_id = :student_id;
```

### Passed courses (latest attempt for each plan placement)

```sql
SELECT p.source_course_code AS course_code,
       COALESCE(c.name_en, p.display_name_en, p.source_name_en) AS course_name,
       a.letter_grade, a.academic_term
FROM student_course_attempts AS a
JOIN study_plan_placements AS p ON p.placement_id = a.placement_id
LEFT JOIN courses AS c ON c.course_id = p.course_id
WHERE a.student_id = :student_id
  AND a.attempt_number = (
      SELECT MAX(a2.attempt_number)
      FROM student_course_attempts AS a2
      WHERE a2.student_id = a.student_id AND a2.placement_id = a.placement_id
  )
  AND a.outcome = 'passed'
ORDER BY p.source_course_code;
```

### Failed courses (latest attempt still failed)

```sql
SELECT p.source_course_code AS course_code,
       COALESCE(c.name_en, p.display_name_en, p.source_name_en) AS course_name,
       a.letter_grade, a.attempt_number, a.academic_term
FROM student_course_attempts AS a
JOIN study_plan_placements AS p ON p.placement_id = a.placement_id
LEFT JOIN courses AS c ON c.course_id = p.course_id
WHERE a.student_id = :student_id
  AND a.attempt_number = (
      SELECT MAX(a2.attempt_number)
      FROM student_course_attempts AS a2
      WHERE a2.student_id = a.student_id AND a2.placement_id = a.placement_id
  )
  AND a.outcome = 'failed';
```

### Current enrollments

```sql
SELECT p.source_course_code AS course_code,
       COALESCE(c.name_en, p.display_name_en, p.source_name_en) AS course_name,
       e.academic_term, e.is_retake
FROM current_student_enrollments AS e
JOIN study_plan_placements AS p ON p.placement_id = e.placement_id
LEFT JOIN courses AS c ON c.course_id = p.course_id
WHERE e.student_id = :student_id
ORDER BY p.source_course_code;
```

### Remaining study-plan placements

This query evaluates each placement separately, which keeps repeated course codes in distinct plan slots.

```sql
SELECT sp.level_no, sp.semester_no, p.source_course_code AS course_code,
       COALESCE(c.name_en, p.display_name_en, p.source_name_en) AS course_name,
       p.is_placeholder, p.is_elective_slot
FROM students AS s
JOIN study_plans AS sp ON sp.program_id = s.program_id
JOIN study_plan_placements AS p ON p.study_plan_id = sp.study_plan_id
LEFT JOIN courses AS c ON c.course_id = p.course_id
WHERE s.student_id = :student_id
  AND NOT EXISTS (
      SELECT 1
      FROM student_course_attempts AS a
      WHERE a.student_id = s.student_id
        AND a.placement_id = p.placement_id
        AND a.attempt_number = (
            SELECT MAX(a2.attempt_number)
            FROM student_course_attempts AS a2
            WHERE a2.student_id = a.student_id AND a2.placement_id = a.placement_id
        )
        AND a.outcome = 'passed'
  )
ORDER BY sp.level_no, sp.semester_no, p.position_no;
```

## Source notes

The four copied JSON files are the build inputs; source JSON and plan values are retained in the database and checked into `source_data/`. The standalone study-plan entries match the plans embedded in their respective catalog JSONs.

The IoT & Big Data Analytics plan includes `BCS222` (“Introduction to Artificial Intelligence”), but its catalog JSON has no `BCS222` row. The plan entry is preserved and listed as unresolved in `data_quality_issues`; no course details were fabricated. The prerequisite lists also refer to `DS321` for Data Science `DS313` and `CS314` for Machine Intelligence `MI412`, but those codes are absent from their respective catalogs; the original prerequisite values are preserved and flagged.

The Data Science and Machine Intelligence catalogs list `GP441` as a 6-credit Graduation Project while their plans place two 3-credit project entries. The IoT catalog lists `IOT442` as 6 credits while its plan places it twice at 3 credits each. The database retains the catalog and per-placement values rather than resolving whether the plan entries divide those course totals. Thirty-eight plan placements also have source course names that differ from their matching catalog names; the two spellings are retained side by side and recorded as informational differences.

## Backend API

The existing FastAPI backend opens catalog and grade information read-only, except for password updates, and exposes:

- `GET /api/academic/programs`
- `POST /api/academic/auth/login` with `{"username":"SYN-DS-004","password":"SYN-DS-004"}`
- `POST /api/academic/auth/change-password` with a bearer token and `current_password` / `new_password`
- `GET /api/academic/me` with a bearer token after the required password update
- `GET /api/academic/students/{student_id}` for the authenticated student's own record

Set `SEMSTER_ACADEMIC_DB` if the database is stored elsewhere. These routes serve the synthetic fixtures; they do not authenticate or identify real students.
