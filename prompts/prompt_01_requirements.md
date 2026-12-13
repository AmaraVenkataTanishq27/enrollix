# Prompt 01 — Requirement Analysis & Scope Separation

**Date:** 2026-12-10  
**Phase:** Requirement Analysis  

## Exact Prompt Used

```text
Act as a software engineering analyst. Read the Course Registration Agentic Workflow assessment brief. Extract every mandatory requirement, technology, database table and field, functional feature, test scenario, documentation item, screenshot requirement and evaluation criterion. Separate exact assessment requirements from proposed implementation choices. Do not generate code yet. Produce a traceable implementation checklist.
```

## Key Outcomes & Decisions

- Confirmed mandatory stack: Python 3.10+, Streamlit, SQLite (`course_registration.db`), Python virtual environment, Git/GitHub.
- Confirmed the four mandatory tables and exact columns: `students`, `courses`, `registration_runs`, `run_steps`.
- Confirmed the exact sequential validation order:
  1. Student verification
  2. Prerequisite verification
  3. Fee verification
  4. Seat availability
  5. Timetable conflict detection
- Confirmed human-in-the-loop gate (`PENDING_APPROVAL`) before any registration or seat deduction occurs, plus pause/resume and duplicate prevention.
