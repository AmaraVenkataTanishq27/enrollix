"""Comprehensive automated test suite for Enrollix (TC-01 through TC-14 + schema checks)."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from ai_assistant import generate_run_explanation
from approval import ApprovalError, confirm_registration, reject_registration
from database import (
    get_all_registrations,
    get_connection,
    get_course,
    get_run,
    get_run_steps,
    init_db,
)
from validators import STEP_ORDER
from workflow import (
    WorkflowError,
    create_run,
    execute_next_step,
    pause_run,
    resume_run,
    run_all_steps,
)


@pytest.fixture()
def db_path(tmp_path: Path) -> Path:
    """Provide an isolated, freshly seeded SQLite database for every test."""
    target = tmp_path / "course_registration.db"
    init_db(target, seed=True)
    return target


def test_schema_has_all_required_tables_and_columns(db_path: Path) -> None:
    """Verify the 4 mandatory tables and every required field exist."""
    required_schema = {
        "students": {"student_id", "student_name", "fee_status"},
        "courses": {"course_code", "course_name", "prerequisite", "available_seats"},
        "registration_runs": {
            "run_id",
            "student_id",
            "course_code",
            "current_step",
            "run_status",
            "pending_approval",
            "updated_at",
        },
        "run_steps": {"step_id", "run_id", "step_name", "step_status", "result_message"},
    }
    with get_connection(db_path) as conn:
        for table, expected_cols in required_schema.items():
            cols = {
                row["name"]
                for row in conn.execute(f"PRAGMA table_info({table})").fetchall()
            }
            assert expected_cols.issubset(cols), f"Missing columns in {table}: {expected_cols - cols}"


def test_tc01_successful_registration_and_seat_deduction_after_confirmation(db_path: Path) -> None:
    """TC-01: All 5 checks pass, approval is pending, seat deducts only after confirm."""
    before_seats = get_course("CS301", db_path=db_path)["available_seats"]

    created = create_run("S101", "CS301", db_path=db_path)
    run_id = created["run"]["run_id"]
    snapshot = run_all_steps(run_id, db_path=db_path)

    assert snapshot["run"]["run_status"] == "PENDING_APPROVAL"
    assert snapshot["run"]["pending_approval"] == 1
    assert [s["step_name"] for s in snapshot["steps"]] == list(STEP_ORDER)
    assert all(s["step_status"] == "PASSED" for s in snapshot["steps"])
    # Seat must NOT change while pending approval
    assert get_course("CS301", db_path=db_path)["available_seats"] == before_seats

    outcome = confirm_registration(run_id, db_path=db_path)
    assert outcome["success"] is True
    assert outcome["idempotent"] is False
    assert get_run(run_id, db_path=db_path)["run_status"] == "COMPLETED"
    assert get_run(run_id, db_path=db_path)["pending_approval"] == 0
    assert get_course("CS301", db_path=db_path)["available_seats"] == before_seats - 1
    regs = get_all_registrations(db_path=db_path)
    assert any(r["student_id"] == "S101" and r["course_code"] == "CS301" for r in regs)


def test_tc02_missing_prerequisite_stops_workflow(db_path: Path) -> None:
    """TC-02: Missing prerequisite fails at step 2; later checks do not run."""
    run_id = create_run("S103", "CS301", db_path=db_path)["run"]["run_id"]
    snapshot = run_all_steps(run_id, db_path=db_path)

    assert snapshot["run"]["run_status"] == "FAILED"
    assert snapshot["run"]["current_step"] == "prerequisite_verification"
    steps = snapshot["steps"]
    assert len(steps) == 2
    assert steps[0]["step_status"] == "PASSED"
    assert steps[1]["step_name"] == "prerequisite_verification"
    assert steps[1]["step_status"] == "FAILED"


def test_tc03_unpaid_fees_stops_workflow(db_path: Path) -> None:
    """TC-03: Unpaid fee_status fails at step 3; no registration or seat deduction."""
    before_seats = get_course("CS301", db_path=db_path)["available_seats"]
    run_id = create_run("S102", "CS301", db_path=db_path)["run"]["run_id"]
    snapshot = run_all_steps(run_id, db_path=db_path)

    assert snapshot["run"]["run_status"] == "FAILED"
    assert snapshot["run"]["current_step"] == "fee_verification"
    assert [s["step_name"] for s in snapshot["steps"]] == list(STEP_ORDER[:3])
    assert snapshot["steps"][2]["step_status"] == "FAILED"
    assert get_course("CS301", db_path=db_path)["available_seats"] == before_seats


def test_tc04_no_available_seats_stops_workflow(db_path: Path) -> None:
    """TC-04: Zero available seats fails at step 4; timetable check does not run."""
    run_id = create_run("S104", "CS304", db_path=db_path)["run"]["run_id"]
    snapshot = run_all_steps(run_id, db_path=db_path)

    assert snapshot["run"]["run_status"] == "FAILED"
    assert snapshot["run"]["current_step"] == "seat_availability"
    assert len(snapshot["steps"]) == 4
    assert snapshot["steps"][3]["step_status"] == "FAILED"


def test_tc05_timetable_conflict_stops_workflow(db_path: Path) -> None:
    """TC-05: Overlapping schedule with existing registration fails at step 5."""
    before_seats = get_course("CS303", db_path=db_path)["available_seats"]
    run_id = create_run("S105", "CS303", db_path=db_path)["run"]["run_id"]
    snapshot = run_all_steps(run_id, db_path=db_path)

    assert snapshot["run"]["run_status"] == "FAILED"
    assert snapshot["run"]["current_step"] == "timetable_conflict"
    assert len(snapshot["steps"]) == 5
    assert snapshot["steps"][4]["step_status"] == "FAILED"
    assert "CS301" in snapshot["steps"][4]["result_message"]
    assert get_course("CS303", db_path=db_path)["available_seats"] == before_seats


def test_tc06_pause_and_resume_from_sqlite_without_duplication(db_path: Path) -> None:
    """TC-06: Pause after 2 steps, reload from SQLite, resume remaining steps cleanly."""
    run_id = create_run("S101", "CS305", db_path=db_path)["run"]["run_id"]

    s1 = execute_next_step(run_id, db_path=db_path)
    assert s1["run"]["run_status"] == "IN_PROGRESS"
    s2 = execute_next_step(run_id, db_path=db_path)
    assert s2["run"]["current_step"] == "fee_verification"

    paused = pause_run(run_id, db_path=db_path)
    assert paused["run"]["run_status"] == "PAUSED"
    assert len(paused["steps"]) == 2
    step_ids_before = [s["step_id"] for s in paused["steps"]]

    # Simulate fresh load & resume from SQLite
    resumed = resume_run(run_id, auto_complete=True, db_path=db_path)
    assert resumed["run"]["run_status"] == "PENDING_APPROVAL"
    assert len(resumed["steps"]) == 5
    # Verify previously completed step rows were preserved, not duplicated or recreated
    assert [s["step_id"] for s in resumed["steps"][:2]] == step_ids_before


def test_tc07_unknown_student_id(db_path: Path) -> None:
    """TC-07: Unknown student fails cleanly at step 1 without crashing."""
    run_id = create_run("S999", "CS301", db_path=db_path)["run"]["run_id"]
    snapshot = run_all_steps(run_id, db_path=db_path)

    assert snapshot["run"]["run_status"] == "FAILED"
    assert snapshot["run"]["current_step"] == "student_verification"
    assert len(snapshot["steps"]) == 1
    assert "not found" in snapshot["steps"][0]["result_message"].lower()


def test_tc08_unknown_course_code(db_path: Path) -> None:
    """TC-08: Unknown course fails cleanly at step 2 with course-not-found message."""
    run_id = create_run("S101", "CS999", db_path=db_path)["run"]["run_id"]
    snapshot = run_all_steps(run_id, db_path=db_path)

    assert snapshot["run"]["run_status"] == "FAILED"
    assert snapshot["run"]["current_step"] == "prerequisite_verification"
    assert len(snapshot["steps"]) == 2
    assert "not found" in snapshot["steps"][1]["result_message"].lower()


def test_tc09_empty_inputs_rejected(db_path: Path) -> None:
    """TC-09: Empty or whitespace-only student ID / course code is rejected."""
    with pytest.raises(WorkflowError):
        create_run("", "CS301", db_path=db_path)
    with pytest.raises(WorkflowError):
        create_run("S101", "   ", db_path=db_path)


def test_tc10_student_rejects_approval(db_path: Path) -> None:
    """TC-10: Rejection sets status to REJECTED and leaves seats unchanged."""
    before_seats = get_course("CS301", db_path=db_path)["available_seats"]
    run_id = create_run("S101", "CS301", db_path=db_path)["run"]["run_id"]
    run_all_steps(run_id, db_path=db_path)

    outcome = reject_registration(run_id, db_path=db_path)
    assert outcome["success"] is True
    run = get_run(run_id, db_path=db_path)
    assert run["run_status"] == "REJECTED"
    assert run["pending_approval"] == 0
    assert get_course("CS301", db_path=db_path)["available_seats"] == before_seats


def test_tc11_resume_or_reconfirm_completed_run_is_idempotent(db_path: Path) -> None:
    """TC-11: Resuming or re-confirming a COMPLETED run creates zero duplicates."""
    before_seats = get_course("CS301", db_path=db_path)["available_seats"]
    run_id = create_run("S101", "CS301", db_path=db_path)["run"]["run_id"]
    run_all_steps(run_id, db_path=db_path)
    confirm_registration(run_id, db_path=db_path)

    resumed = resume_run(run_id, db_path=db_path)
    assert resumed["action"] == "noop_terminal"
    reconfirmed = confirm_registration(run_id, db_path=db_path)
    assert reconfirmed["idempotent"] is True

    assert get_course("CS301", db_path=db_path)["available_seats"] == before_seats - 1
    matching_regs = [
        r
        for r in get_all_registrations(db_path=db_path)
        if r["student_id"] == "S101" and r["course_code"] == "CS301"
    ]
    assert len(matching_regs) == 1


def test_tc12_two_requests_competing_for_final_seat(db_path: Path) -> None:
    """TC-12: Only one request can claim the last seat (CS306 has 1 seat)."""
    assert get_course("CS306", db_path=db_path)["available_seats"] == 1

    run1 = create_run("S101", "CS306", db_path=db_path)["run"]["run_id"]
    run2 = create_run("S104", "CS306", db_path=db_path)["run"]["run_id"]
    assert run_all_steps(run1, db_path=db_path)["run"]["run_status"] == "PENDING_APPROVAL"
    assert run_all_steps(run2, db_path=db_path)["run"]["run_status"] == "PENDING_APPROVAL"

    first = confirm_registration(run1, db_path=db_path)
    second = confirm_registration(run2, db_path=db_path)

    assert first["success"] is True
    assert second["success"] is False
    assert "no seats available" in second["message"].lower()
    assert get_course("CS306", db_path=db_path)["available_seats"] == 0
    assert get_run(run2, db_path=db_path)["run_status"] == "FAILED"


def test_tc13_database_error_during_confirmation_rolls_back(db_path: Path) -> None:
    """TC-13: Transaction failure during confirmation rolls back seat & registration."""
    before_seats = get_course("CS301", db_path=db_path)["available_seats"]
    run_id = create_run("S101", "CS301", db_path=db_path)["run"]["run_id"]
    run_all_steps(run_id, db_path=db_path)

    def _boom(_conn: sqlite3.Connection) -> None:
        raise sqlite3.OperationalError("Simulated disk error before commit")

    with pytest.raises(sqlite3.OperationalError):
        confirm_registration(run_id, db_path=db_path, _pre_commit_hook=_boom)

    assert get_course("CS301", db_path=db_path)["available_seats"] == before_seats
    assert get_run(run_id, db_path=db_path)["run_status"] == "PENDING_APPROVAL"
    assert not any(
        r["student_id"] == "S101" and r["course_code"] == "CS301"
        for r in get_all_registrations(db_path=db_path)
    )


def test_tc14_llm_unavailable_falls_back_to_mock_mode(
    db_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """TC-14: Unavailable live LLM falls back cleanly to Mock AI Mode without affecting workflow."""
    monkeypatch.setenv("AI_MODE", "live")
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    monkeypatch.setenv("LLM_API_BASE_URL", "http://127.0.0.1:59999/v1")
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "1")

    run_id = create_run("S101", "CS301", db_path=db_path)["run"]["run_id"]
    snapshot = run_all_steps(run_id, db_path=db_path)

    explanation = generate_run_explanation(snapshot["run"], snapshot["steps"])
    assert explanation["is_mock"] is True
    assert explanation["fallback_used"] is True
    assert "mock ai mode" in explanation["mode_label"].lower()
    assert snapshot["run"]["run_status"] == "PENDING_APPROVAL"


def test_ui_end_to_end_flows_and_routing(db_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify Streamlit UI navigation, New Registration routing, Approval refresh, and Pause/Resume."""
    from streamlit.testing.v1 import AppTest

    monkeypatch.setenv("ENROLLIX_DB_PATH", str(db_path))

    # 1. Start on Dashboard, jump to New Registration via top nav
    app_file = Path(__file__).resolve().parent.parent / "app.py"
    at = AppTest.from_file(app_file, default_timeout=10).run()
    assert not at.exception
    assert at.session_state["active_page"] == "Dashboard"

    at.button(key="top_nav_New Registration").click().run()
    assert at.session_state["active_page"] == "New Registration"

    # 2. Pick S101 -> CS301 from Directory Picker and submit -> must route to Approval
    at.selectbox[0].set_value("S101").run()
    at.selectbox[1].set_value("CS301").run()
    submit_btn = next(b for b in at.button if b.label == "Start Registration Workflow")
    submit_btn.click().run()

    assert not at.exception
    assert at.session_state["active_page"] == "Approval"
    assert any("passed all 5 checks" in s.value.lower() for s in at.success)

    # 3. Confirm registration -> must refresh cleanly with NO stale Confirm/Reject buttons
    confirm_btn = next(b for b in at.button if "Confirm Registration" in b.label)
    confirm_btn.click().run()

    assert not at.exception
    assert at.session_state["active_page"] == "Approval"
    assert any("confirmed for S101 in CS301" in s.value for s in at.success)
    assert not any("Confirm Registration" in b.label for b in at.button)

    # 4. Submit failing case S104 -> CS304 -> must route to Workflow Monitor showing error banner
    at.button(key="top_nav_New Registration").click().run()
    at.selectbox[0].set_value("S104").run()
    at.selectbox[1].set_value("CS304").run()
    next(b for b in at.button if b.label == "Start Registration Workflow").click().run()

    assert not at.exception
    assert at.session_state["active_page"] == "Workflow Monitor"
    assert any("Seat Availability" in e.value for e in at.error)

    # 5. Submit Pause & Resume case S101 -> CS305 -> must route to Workflow Monitor (PAUSED) then Approval on Resume
    at.button(key="top_nav_New Registration").click().run()
    at.selectbox[0].set_value("S101").run()
    at.selectbox[1].set_value("CS305").run()
    at.radio[1].set_value("Run First 2 Steps & Pause Automatically")
    next(b for b in at.button if b.label == "Start Registration Workflow").click().run()

    assert not at.exception
    assert at.session_state["active_page"] == "Workflow Monitor"
    resume_btn = next(b for b in at.button if "Resume & Complete Validations" in b.label)
    resume_btn.click().run()

    assert not at.exception
    assert at.session_state["active_page"] == "Approval"

    # 6. Verify Custom ID mode works for unknown student (S999 -> CS301) -> Workflow Monitor
    at.button(key="top_nav_New Registration").click().run()
    at.radio[0].set_value("Enter Custom Student ID / Course Code").run()
    at.text_input[0].input("S999")
    at.text_input[1].input("CS301")
    next(b for b in at.button if b.label == "Start Registration Workflow").click().run()

    assert not at.exception
    assert at.session_state["active_page"] == "Workflow Monitor"
    assert any("Student Check" in e.value for e in at.error)

