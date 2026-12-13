# Prompt 02 — System & Workflow Orchestration Design

**Date:** 2026-12-10  
**Phase:** Workflow & Architecture Design  

## Exact Prompt Used

```text
Design a controlled course-registration workflow. It must accept student ID and course code, then execute in order: student verification, prerequisite check, fee-status check, seat availability check and timetable-conflict detection. Stop at the first failed validation. Persist current step, run status, pending approval and every step result in SQLite. After all checks pass, wait for explicit student confirmation. Support pause/resume and prevent duplicate registration. Do not let an LLM override deterministic eligibility rules.
```

## Key Outcomes & Decisions

- Separated deterministic validation (`validators.py`), workflow orchestration (`workflow.py`), atomic approval (`approval.py`), SQLite persistence (`database.py`), UI (`app.py`), and optional LLM explanation (`ai_assistant.py`).
- Defined explicit run statuses: `IN_PROGRESS`, `PAUSED`, `PENDING_APPROVAL`, `COMPLETED`, `FAILED`, `REJECTED`.
- Designed `execute_next_step`, `pause_run`, and `resume_run` so completed steps in `run_steps` are skipped upon resume rather than duplicated.
