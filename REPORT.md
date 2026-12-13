# Enrollix — Project Report

**Project:** Enrollix — Course Registration Agentic Workflow  
**Stack:** Python 3.12, Streamlit, SQLite (`course_registration.db`), `python-dotenv`, `pytest`  
**Date:** 10 December 2026  

---

## 1. Problem Statement

At the start of each semester, students submit elective registration requests that staff manually validate across five sequential checks: student identity, prerequisite completion, fee clearance, seat availability, and timetable clash detection. Manual handling is slow, error-prone, and lacks durable tracking when a workflow is interrupted.

Enrollix automates this process as a controlled, multi-step workflow backed by SQLite so every check runs in strict order, intermediate state and step outcomes persist across interruptions, and registration occurs only after explicit student confirmation.

---

## 2. Features Implemented

| Requirement ID | Feature | Implementation |
| --- | --- | --- |
| **FR-01** | Start registration request | `workflow.create_run()` validates non-empty inputs, normalizes IDs, and creates a unique `RUN-XXXXXXXX` record in `registration_runs`. |
| **FR-02** | Sequential validation | `validators.py` and `workflow.py` execute Student → Prerequisite → Fee → Seat → Timetable checks in strict order, stopping on the first failure. |
| **FR-03** | Explicit workflow state | `current_step`, `run_status`, `pending_approval`, and `updated_at` persist in `registration_runs`; every step outcome persists in `run_steps`. |
| **FR-04** | Human confirmation gate | Eligible runs enter `PENDING_APPROVAL` (`pending_approval = 1`). Seats are deducted only when the user explicitly clicks **Confirm Registration**. |
| **FR-05** | Pause and resume | `pause_run()` saves `PAUSED` state in SQLite; `resume_run()` skips already-`PASSED` steps in `run_steps` and continues from the saved checkpoint. |
| **FR-06** | Duplicate prevention | `approval.confirm_registration()` and `workflow.resume_run()` are idempotent for `COMPLETED`/`REJECTED` runs, backed by `UNIQUE(student_id, course_code)` in `course_registrations`. |
| **Optional AI** | AI Workflow Summary | `ai_assistant.py` provides environment-configured LLM summaries with a clearly labelled **Mock AI Mode (Deterministic Explainer)** fallback. |

---

## 3. Application Architecture & Workflow

```text
app.py (Streamlit UI: Dashboard, New Registration, Workflow Monitor, Approval, History)
   ├── workflow.py (Run creation, sequential stepping, pause/resume)
   │      └── validators.py (5 deterministic SQLite validation functions)
   ├── approval.py (Approval summary, BEGIN IMMEDIATE rechecks, atomic commit/rollback)
   ├── ai_assistant.py (Optional OpenAI-compatible summary + Mock AI Mode fallback)
   └── database.py (Schema DDL, data/seed_data.sql seeding, parameterized queries)
          └── course_registration.db (SQLite)
```

### Workflow Sequence
1. User submits `student_id` and `course_code` → `registration_runs` row created (`IN_PROGRESS`).
2. Five checks run sequentially: `student_verification` → `prerequisite_verification` → `fee_verification` → `seat_availability` → `timetable_conflict`.
3. First failed check records `FAILED` in `run_steps` and sets `registration_runs.run_status = 'FAILED'`.
4. Passing all five checks sets `run_status = 'PENDING_APPROVAL'` and `pending_approval = 1`.
5. On explicit confirmation, `approval.confirm_registration()` rechecks fees, seats, and timetable inside a `BEGIN IMMEDIATE` transaction, decrements `available_seats`, inserts into `course_registrations`, and sets `run_status = 'COMPLETED'`.

---

## 4. Database Design (`course_registration.db`)

### Mandatory Tables
1. `students (student_id, student_name, fee_status)`
2. `courses (course_code, course_name, prerequisite, available_seats)`
3. `registration_runs (run_id, student_id, course_code, current_step, run_status, pending_approval, updated_at)`
4. `run_steps (step_id, run_id, step_name, step_status, result_message)`

### Supporting Tables
5. `student_completed_courses (student_id, course_code)` — Tracks completed prerequisites.
6. `course_schedule (schedule_id, course_code, day_of_week, start_time, end_time)` — Enables interval-overlap clash detection.
7. `course_registrations (registration_id, student_id, course_code, registered_at, registration_status)` — Records confirmed registrations with `UNIQUE(student_id, course_code)`.

---

## 5. Screenshots

Capture screenshots from the running Streamlit application into `screenshots/` using the step-by-step usage guide in `README.md` before final submission:
- Dashboard running (`01_dashboard.png`)
- New Registration input (`02_new_registration.png`)
- Approval screen before confirmation (`03_approval_pending.png`)
- Confirmed registration & seat decrement (`04_registration_confirmed.png`)
- Validation failure stop (`05_validation_failed.png`)
- Paused & resumed workflow (`06_pause_resume.png`)
- Registration History & DB tables (`07_history_db.png`)

---

## 6. Prompts Used

All prompts used during requirement analysis, workflow design, database design, application generation, and testing/refinement are preserved in the `prompts/` directory:
- `prompts/prompt_01_requirements.md`
- `prompts/prompt_02_workflow_design.md`
- `prompts/prompt_03_database_design.md`
- `prompts/prompt_04_application.md`
- `prompts/prompt_05_testing.md`

---

## 7. Testing Performed

Automated tests in `tests/test_enrollix.py` were executed via `.venv\Scripts\python.exe -m pytest -v` and **all 16 tests passed in 6.83s** (covering `TC-01` through `TC-14`, database schema integrity, and end-to-end Streamlit UI navigation/routing via `AppTest`):

| Test ID | Scenario | Result |
| --- | --- | --- |
| Schema Check | All 4 mandatory tables and required columns exist | PASSED |
| TC-01 | Successful registration (`S101` → `CS301`), seat deducted only after confirm | PASSED |
| TC-02 | Missing prerequisite (`S103` → `CS301`) stops at step 2 | PASSED |
| TC-03 | Unpaid fees (`S102` → `CS301`) stops at step 3 | PASSED |
| TC-04 | Zero seats (`S104` → `CS304`) stops at step 4 | PASSED |
| TC-05 | Timetable conflict (`S105` → `CS303` vs `CS301`) stops at step 5 | PASSED |
| TC-06 | Pause after 2 steps and resume from SQLite without duplicating steps | PASSED |
| TC-07 | Unknown student ID (`S999` → `CS301`) fails cleanly at step 1 | PASSED |
| TC-08 | Unknown course code (`S101` → `CS999`) fails cleanly at step 2 | PASSED |
| TC-09 | Empty/whitespace inputs rejected with `WorkflowError` | PASSED |
| TC-10 | Student rejects approval (`REJECTED`, seats unchanged) | PASSED |
| TC-11 | Resume/reconfirm `COMPLETED` run creates zero duplicates | PASSED |
| TC-12 | Two requests competing for final seat (`CS306`, 1 seat) — only 1 succeeds | PASSED |
| TC-13 | Database error before commit rolls back seat & registration cleanly | PASSED |
| TC-14 | Unavailable live LLM falls back to Mock AI Mode cleanly | PASSED |
| UI E2E | Streamlit `AppTest` navigation, New Registration routing, Approval refresh, Pause/Resume, and custom ID error handling | PASSED |

---

## 8. Limitations and Future Improvements

- **Current Limitations:** Single-node SQLite persistence without multi-user authentication, institutional ERP integration, or live waitlist notifications.
- **Future Enhancements:** Add waitlist queuing when `available_seats == 0`, advisor override workflows with audit signatures, and REST API endpoints alongside Streamlit.

---

## 9. Learning Outcomes

- Designing deterministic, auditable agentic workflows with explicit state machines in SQLite.
- Preventing race conditions and duplicate enrollments using `BEGIN IMMEDIATE` transactions and idempotent confirmation gates.
- Decoupling optional LLM summarization from authoritative business logic with graceful Mock Mode fallback.
