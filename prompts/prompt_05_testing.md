# Prompt 05 — Testing, Edge-Case Hardening & Verification

**Date:** 2026-12-10  
**Phase:** Testing & Improvement  

## Exact Prompt Used

```text
Review the application against the assessment. Execute and report the six required scenarios: successful registration, missing prerequisite, unpaid fees, no seats, timetable conflict and pause/resume. Also test invalid inputs, rejection, duplicate resume, concurrent final-seat requests, transaction rollback and unavailable LLM. Identify defects, fix them and provide evidence. Do not claim tests passed unless they were actually executed.
```

## Follow-Up Refinement Prompts

1. **Navigation Widget State Sync Fix (2026-12-10):**
   ```text
   Inspect app.py sidebar radio navigation when programmatic buttons (Quick Actions, New Registration redirect, Workflow Monitor -> Approval) call navigate_to(). Ensure st.radio syncs via pending_page before widget instantiation so no StreamlitAPIException occurs.
   ```
2. **UI & End-to-End Screenshot Verification (2026-12-10):**
   ```text
   Run the automated pytest suite covering TC-01 through TC-14, launch the Streamlit app inside .venv, exercise the main user flows in a live browser, and capture real screenshots into screenshots/ for the project report.
   ```
