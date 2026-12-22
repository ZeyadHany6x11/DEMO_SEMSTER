# SEMSTER Operations Research Lab

This standalone Python app uses Google's OR-Tools CP-SAT solver to build a multi-semester plan for unfinished SEMSTER study-plan courses. It uses the project database for the English course names, curriculum placements, prerequisite links, and clearly labeled synthetic student records.

## Run the app

From the SEMSTER project root in PowerShell:

```powershell
py -3.12 -m pip install -r or_optimization\requirements.txt
py -3.12 -m streamlit run or_optimization\app.py
```

Streamlit opens the local planning interface in a browser. The app reads `database\university_academic_records.db`; if the database is missing, create it from the source data:

```powershell
py -3.12 database\build_university_database.py
```

## What the solver decides

The model assigns every unfinished, catalog-backed study-plan placement to a future semester. It respects the selected credit-hour limit, repeats the source plan's first-semester and second-semester pattern, places prerequisites before dependent courses, keeps corequisites together when their source values can be resolved, and schedules split placements of the same catalog course in separate terms.

The solver optimizes in this order:

1. Finish the modeled study plan in as few semesters as possible.
2. Schedule failed courses as early as possible when they are still outstanding.
3. Spread course credits as evenly as possible across the shortest feasible plan.

The application shows the recommended term sequence, course assignments, credit loads, solver status, and the mathematical model. See [MODEL.md](MODEL.md) for the equations and [REPORT.md](REPORT.md) for the English project story.

## Data and planning assumptions

- The sample student records are synthetic fixtures from SEMSTER's local academic database. The app does not load real student accounts or call a remote service.
- Passed courses are treated as complete. Current enrollments are treated as completed before the first planned term, so the plan assumes the student passes those courses.
- Course availability is inferred from each placement's position in the study plan. The source database does not provide a confirmed live course-offering calendar.
- Unfinished placeholders and plan slots without a catalog match are not assigned. The interface reports these slots for adviser review.
- Prerequisite links that do not match a listed course or plan slot are reported and left unenforced. The catalog contains a few unresolved source values.
- This is an academic decision-support prototype. The university's approved course offering, advising, and registration rules remain authoritative.

## Files

| File | Purpose |
| --- | --- |
| `app.py` | English Streamlit interface and roadmap visualizations |
| `optimizer.py` | SQLite data preparation and OR-Tools CP-SAT model |
| `MODEL.md` | Decision variables, objective, constraints, and equations |
| `REPORT.md` | Plain-language English report for the assignment |
| `requirements.txt` | Python packages for the standalone app |
