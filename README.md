# Enrollix — Course Registration Agentic Workflow

Enrollix is a controlled, SQLite-backed multi-step course registration workflow built with **Python 3.12**, **Streamlit**, and **SQLite**. It automates student elective registration checks in strict deterministic order, persists workflow state and step outcomes after every step, supports genuine database-backed pause/resume, and enforces an explicit human-in-the-loop confirmation gate before reserving a seat.

---

## Features

- **5-Step Sequential Validation Engine (`validators.py`)**:
  1. **Student Verification** — Confirms `student_id` exists in `students`.
  2. **Prerequisite Verification** — Confirms course exists and required prerequisite appears in `student_completed_courses` (passes automatically if `None`).
  3. **Fee Verification** — Confirms student `fee_status` is `Paid`.
  4. **Seat Availability** — Confirms `available_seats > 0`.
  5. **Timetable Conflict Detection** — Blocks duplicate enrollment and checks for time overlaps against confirmed registrations in `course_schedule`.
- **SQLite Workflow State Persistence (`database.py`, `workflow.py`)**:
  - Persists every run (`registration_runs`) and step outcome (`run_steps`) in `course_registration.db`.
  - Stops immediately at the first failed validation.
  - Supports **Pause & Resume** from saved SQLite state without duplicating completed steps.
- **Atomic Human Approval Gate (`approval.py`)**:
  - Holds eligible runs in `PENDING_APPROVAL` without deducting seats until the student explicitly clicks **Confirm Registration** or **Reject Registration**.
  - Uses `BEGIN IMMEDIATE` transactions to recheck seat availability and fees at confirmation time, insert into `course_registrations`, and decrement `available_seats` atomically.
  - Idempotent confirmation and resume guards prevent duplicate registrations.
- **Optional AI Explainer with Mock Mode (`ai_assistant.py`)**:
  - Reads `AI_MODE`, `LLM_API_KEY`, `LLM_API_BASE_URL`, and `LLM_MODEL` from environment variables (`.env`).
  - Uses a clearly labelled **Mock AI Mode (Deterministic Explainer)** by default or whenever a live endpoint is unavailable. The AI layer never overrides deterministic eligibility checks.

---

## Folder Structure

```text
enrollix/
├── app.py                     # Streamlit UI (Dashboard, New Request, Monitor, Approval, History)
├── database.py                # SQLite schema, initialization, seeding, and parameterized queries
├── validators.py              # Five deterministic validation checks
├── workflow.py                # Run creation, sequential stepping, pause/resume orchestration
├── approval.py                # Approval summary, atomic confirmation, rejection, idempotency
├── ai_assistant.py            # Optional LLM explainer + Mock AI Mode fallback
├── data/
│   └── seed_data.sql          # Fictional sample students, courses, prerequisites, schedules
├── tests/
│   └── test_enrollix.py       # Automated pytest suite covering TC-01 through TC-14
├── prompts/
│   ├── prompt_01_requirements.md
│   ├── prompt_02_workflow_design.md
│   ├── prompt_03_database_design.md
│   ├── prompt_04_application.md
│   └── prompt_05_testing.md
├── screenshots/               # Captured evidence screenshots
├── REPORT.md                  # Complete 9-section assessment project report
├── requirements.txt
├── .env.example
├── .gitignore
└── README.md
```

---

## Setup & Run Instructions

### Quick Launch on Windows (One-Click)

Double-click **`run_enrollix.bat`** (or run `.\run_enrollix.bat` in terminal). It automatically creates `.venv` if missing, installs `requirements.txt`, initializes `course_registration.db`, and launches Streamlit.

### 1. Create and Activate Virtual Environment

**Windows (PowerShell):**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

**macOS / Linux:**
```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 2. Install Dependencies

```bash
pip install -r requirements.txt
```

### 3. Configure Environment Variables (Optional)

Copy `.env.example` to `.env` if you want to customize AI settings:

```bash
cp .env.example .env
```

By default (`AI_MODE=mock` or empty `LLM_API_KEY`), Enrollix runs in **Mock AI Mode (Deterministic Explainer)**. To use an OpenAI-compatible instructor endpoint, set:

```env
AI_MODE=live
LLM_API_KEY=your_api_key_here
LLM_API_BASE_URL=https://api.openai.com/v1
LLM_MODEL=gpt-4o-mini
```

> Never commit `.env` or real API keys to GitHub.

### 4. Initialize Database (Automatic or Manual)

`app.py` automatically creates and seeds `course_registration.db` on startup if it does not exist. You can also initialize it manually:

```bash
python database.py
```

### 5. Launch the Streamlit Application

```bash
streamlit run app.py
```

---

## Sample Seed Data (`data/seed_data.sql`)

### Students
| `student_id` | `student_name` | `fee_status` | Completed Courses | Existing Registrations |
| --- | --- | --- | --- | --- |
| `S101` | Aarav Sharma | `Paid` | `CS201`, `CS202` | None |
| `S102` | Ananya Rao | `Unpaid` | `CS201`, `CS202` | None |
| `S103` | Rahul Kumar | `Paid` | `CS202` | None |
| `S104` | Meera Nair | `Paid` | `CS201`, `CS202` | None |
| `S105` | Karan Singh | `Paid` | `CS201`, `CS202`, `CS301` | `CS301` (Mon/Wed 09:00–10:30) |
| `S106` | Diya Patel | `Paid` | `CS201`, `CS202`, `CS301` | None (Demo `PENDING_APPROVAL` for `CS302`) |
| `S107` | Vikram Joshi | `Unpaid` | `CS201` | None (Demo `FAILED` for `CS301`) |
| `S108` | Neha Gupta | `Paid` | None | None |
| `S109` | Rohan Verma | `Paid` | `CS201`, `CS202`, `CS301` | `CS302` (Tue/Thu 10:00–11:30) |
| `S110` | Priya Menon | `Paid` | `CS201`, `CS202`, `CS301`, `CS305` | `CS309` (Fri 10:30–12:00) |
| `S111` | Aditya Kulkarni | `Unpaid` | `CS201`, `CS202`, `CS301` | None |
| `S112` | Sneha Iyer | `Paid` | `CS201`, `CS202`, `CS301` | None (Demo `REJECTED` for `CS309`) |
| `S113` | Ishaan Malhotra | `Paid` | `CS201`, `CS202`, `CS301`, `CS302` | `CS308` (Mon/Wed 14:00–15:30) |
| `S114` | Kavya Reddy | `Paid` | `CS201`, `CS202` | None |
| `S115` | Arjun Deshmukh | `Unpaid` | `CS201`, `CS202`, `CS301` | None |
| `S116` | Tanvi Chatterjee | `Paid` | `CS201`, `CS202`, `CS301`, `CS305` | `CS310` (Wed 15:30–17:00) |
| `S117` | Siddharth Joshi | `Paid` | `CS202` | None |
| `S118` | Anjali Menon | `Paid` | `CS201`, `CS202`, `CS301` | None |
| `S119` | Kabir Khanna | `Unpaid` | None | None |
| `S120` | Riya Kapoor | `Paid` | `CS201`, `CS202`, `CS301`, `CS302` | None |

### Courses
| `course_code` | `course_name` | `prerequisite` | `available_seats` | Schedule |
| --- | --- | --- | --- | --- |
| `CS301` | Data Science | `CS201` | `10` | Mon/Wed 09:00–10:30 |
| `CS302` | Machine Learning | `CS301` | `5` | Tue/Thu 10:00–11:30 |
| `CS303` | Web Development | `None` | `8` | Mon/Wed 10:00–11:30 |
| `CS304` | Cloud Computing | `CS202` | `0` | Fri 14:00–15:30 |
| `CS305` | Cyber Security | `CS201` | `6` | Tue/Thu 10:30–12:00 |
| `CS306` | Quantum Computing | `None` | `1` | Fri 09:00–10:30 |
| `CS307` | Distributed Systems | `CS202` | `4` | Tue/Thu 14:00–15:30 |
| `CS308` | Natural Language Processing | `CS302` | `7` | Mon/Wed 14:00–15:30 |
| `CS309` | UI/UX Engineering | `None` | `12` | Fri 10:30–12:00 |
| `CS310` | Blockchain Systems | `CS305` | `3` | Wed 15:30–17:00 |

---

## Running Automated Tests

Execute the full automated test suite (covering TC-01 through TC-14 plus schema checks):

```bash
pytest -v
```

### Quick Manual Verification Guide in the UI
- **TC-01 (Success):** Submit `S101` + `CS301` → observe all 5 steps pass → `PENDING_APPROVAL` → click **Confirm Registration** → seat count drops from `10` to `9`.
- **TC-02 (Missing Prerequisite):** Submit `S103` + `CS301` → stops at Step 2 (`prerequisite_verification`).
- **TC-03 (Unpaid Fees):** Submit `S102` + `CS301` → stops at Step 3 (`fee_verification`).
- **TC-04 (No Seats):** Submit `S104` + `CS304` → stops at Step 4 (`seat_availability`).
- **TC-05 (Timetable Conflict):** Submit `S105` + `CS303` → stops at Step 5 (`timetable_conflict` vs `CS301`).
- **TC-06 (Pause & Resume):** Submit `S101` + `CS305` using *Step-by-Step Mode* or *Run First 2 Steps & Pause Automatically*, refresh or navigate away, then open **Workflow Monitor** and click **Resume & Complete Validations**.
