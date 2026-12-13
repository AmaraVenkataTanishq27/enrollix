# Prompt 03 — SQLite Database & Seed Data Design

**Date:** 2026-12-10  
**Phase:** Database Design  

## Exact Prompt Used

```text
Create SQLite database course_registration.db with the four required tables and all fields specified in the assessment: students, courses, registration_runs and run_steps. Explain keys and relationships. Identify any additional supporting tables needed for completed prerequisites, course schedules and confirmed registrations, without replacing mandatory tables. Add at least five fictional students and five courses, plus coherent supporting test data. Use constraints and parameterized queries.
```

## Key Outcomes & Decisions

- Created all four mandatory tables plus three supporting tables: `student_completed_courses`, `course_schedule`, and `course_registrations`.
- Added `UNIQUE(run_id, step_name)` on `run_steps` and `UNIQUE(student_id, course_code)` on `course_registrations` for structural duplicate protection.
- Deliberately avoided a hard SQLite foreign key constraint on `registration_runs(student_id, course_code)` so invalid student (`S999`) or course (`CS999`) requests (TC-07, TC-08) still persist an audit trail in `registration_runs` and `run_steps`.
