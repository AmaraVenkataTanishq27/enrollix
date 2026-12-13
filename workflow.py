"""Controlled multi-step workflow orchestration with SQLite state and pause/resume."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

from database import db_session, get_run, get_run_steps, utc_now_iso
from validators import STEP_ORDER, VALIDATOR_REGISTRY, ValidationResult


class WorkflowError(ValueError):
    """Raised when a workflow input or state transition is invalid."""


def normalize_identifier(value: str | None) -> str:
    """Normalize student ID or course code inputs and reject empty values."""
    cleaned = (value or "").strip().upper()
    if not cleaned:
        raise WorkflowError("Student ID and Course Code must both be non-empty.")
    return cleaned


def _build_snapshot(
    run_id: str,
    db_path: str | Path | None = None,
    last_result: ValidationResult | None = None,
    action: str = "updated",
    message: str = "",
) -> dict[str, Any]:
    run = get_run(run_id, db_path=db_path)
    steps = get_run_steps(run_id, db_path=db_path)
    return {
        "action": action,
        "message": message,
        "run": run,
        "steps": steps,
        "last_result": last_result,
    }


def create_run(
    student_id: str | None,
    course_code: str | None,
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    """Create a new persisted registration run in SQLite starting at Step 1."""
    clean_student = normalize_identifier(student_id)
    clean_course = normalize_identifier(course_code)
    run_id = f"RUN-{uuid.uuid4().hex[:8].upper()}"
    now = utc_now_iso()

    with db_session(db_path) as conn:
        conn.execute(
            """
            INSERT INTO registration_runs (
                run_id, student_id, course_code, current_step,
                run_status, pending_approval, updated_at
            )
            VALUES (?, ?, ?, ?, 'IN_PROGRESS', 0, ?)
            """,
            (run_id, clean_student, clean_course, STEP_ORDER[0], now),
        )

    return _build_snapshot(
        run_id,
        db_path=db_path,
        action="created",
        message=f"Created workflow run {run_id} for {clean_student} -> {clean_course}.",
    )


def execute_next_step(
    run_id: str,
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    """Execute the next uncompleted validation step for an IN_PROGRESS run."""
    with db_session(db_path) as conn:
        run_row = conn.execute(
            "SELECT * FROM registration_runs WHERE run_id = ?",
            (run_id,),
        ).fetchone()
        if run_row is None:
            raise WorkflowError(f"Run '{run_id}' does not exist.")

        status = run_row["run_status"]
        if status in ("COMPLETED", "REJECTED", "FAILED", "PENDING_APPROVAL", "PAUSED"):
            return _build_snapshot(
                run_id,
                db_path=db_path,
                action="noop",
                message=f"Run {run_id} is currently {status}; no step executed.",
            )

        existing_steps = conn.execute(
            "SELECT step_name, step_status FROM run_steps WHERE run_id = ?",
            (run_id,),
        ).fetchall()
        passed_steps = {
            row["step_name"] for row in existing_steps if row["step_status"] == "PASSED"
        }

        next_step_index: int | None = None
        for idx, step_name in enumerate(STEP_ORDER):
            if step_name not in passed_steps:
                next_step_index = idx
                break

        if next_step_index is None:
            now = utc_now_iso()
            conn.execute(
                """
                UPDATE registration_runs
                SET current_step = 'approval_pending',
                    run_status = 'PENDING_APPROVAL',
                    pending_approval = 1,
                    updated_at = ?
                WHERE run_id = ?
                """,
                (now, run_id),
            )
            return _build_snapshot(
                run_id,
                db_path=db_path,
                action="pending_approval",
                message="All five validations already passed; awaiting confirmation.",
            )

        step_name = STEP_ORDER[next_step_index]
        validator = VALIDATOR_REGISTRY[step_name]
        result = validator(conn, run_row["student_id"], run_row["course_code"])

        conn.execute(
            """
            INSERT INTO run_steps (run_id, step_name, step_status, result_message)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(run_id, step_name) DO UPDATE SET
                step_status = excluded.step_status,
                result_message = excluded.result_message
            """,
            (run_id, step_name, result.step_status, result.message),
        )

        now = utc_now_iso()
        if not result.passed:
            conn.execute(
                """
                UPDATE registration_runs
                SET current_step = ?,
                    run_status = 'FAILED',
                    pending_approval = 0,
                    updated_at = ?
                WHERE run_id = ?
                """,
                (step_name, now, run_id),
            )
            action = "failed"
            msg = result.message
        elif next_step_index == len(STEP_ORDER) - 1:
            conn.execute(
                """
                UPDATE registration_runs
                SET current_step = 'approval_pending',
                    run_status = 'PENDING_APPROVAL',
                    pending_approval = 1,
                    updated_at = ?
                WHERE run_id = ?
                """,
                (now, run_id),
            )
            action = "pending_approval"
            msg = "All 5 validation checks passed. Waiting for explicit student confirmation."
        else:
            upcoming_step = STEP_ORDER[next_step_index + 1]
            conn.execute(
                """
                UPDATE registration_runs
                SET current_step = ?,
                    run_status = 'IN_PROGRESS',
                    pending_approval = 0,
                    updated_at = ?
                WHERE run_id = ?
                """,
                (upcoming_step, now, run_id),
            )
            action = "step_passed"
            msg = result.message

    return _build_snapshot(
        run_id,
        db_path=db_path,
        last_result=result,
        action=action,
        message=msg,
    )


def pause_run(run_id: str, db_path: str | Path | None = None) -> dict[str, Any]:
    """Pause an IN_PROGRESS workflow run in SQLite while preserving completed steps."""
    with db_session(db_path) as conn:
        run_row = conn.execute(
            "SELECT run_status, current_step FROM registration_runs WHERE run_id = ?",
            (run_id,),
        ).fetchone()
        if run_row is None:
            raise WorkflowError(f"Run '{run_id}' does not exist.")

        if run_row["run_status"] != "IN_PROGRESS":
            raise WorkflowError(
                f"Only IN_PROGRESS runs can be paused (current status: {run_row['run_status']})."
            )

        conn.execute(
            """
            UPDATE registration_runs
            SET run_status = 'PAUSED', updated_at = ?
            WHERE run_id = ?
            """,
            (utc_now_iso(), run_id),
        )

    return _build_snapshot(
        run_id,
        db_path=db_path,
        action="paused",
        message=f"Run {run_id} paused at step '{run_row['current_step']}'.",
    )


def run_all_steps(
    run_id: str,
    stop_after_steps: int | None = None,
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    """Run sequential validations until terminal state, approval gate, or optional pause point."""
    steps_executed = 0
    snapshot = _build_snapshot(run_id, db_path=db_path)
    if snapshot["run"] is None:
        raise WorkflowError(f"Run '{run_id}' does not exist.")

    while snapshot["run"]["run_status"] == "IN_PROGRESS":
        if stop_after_steps is not None and steps_executed >= stop_after_steps:
            return pause_run(run_id, db_path=db_path)
        snapshot = execute_next_step(run_id, db_path=db_path)
        steps_executed += 1

    return snapshot


def resume_run(
    run_id: str,
    auto_complete: bool = True,
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    """Resume a workflow from SQLite without repeating completed steps or duplicating registrations."""
    run = get_run(run_id, db_path=db_path)
    if run is None:
        raise WorkflowError(f"Run '{run_id}' does not exist.")

    status = run["run_status"]
    if status in ("COMPLETED", "REJECTED"):
        return _build_snapshot(
            run_id,
            db_path=db_path,
            action="noop_terminal",
            message=(
                f"Run {run_id} is already {status}. No steps were re-executed "
                "and no duplicate registration was created."
            ),
        )

    if status == "PENDING_APPROVAL":
        return _build_snapshot(
            run_id,
            db_path=db_path,
            action="awaiting_approval",
            message=(
                f"Run {run_id} already passed all 5 checks and is awaiting "
                "explicit student confirmation."
            ),
        )

    if status == "FAILED":
        return _build_snapshot(
            run_id,
            db_path=db_path,
            action="already_failed",
            message=(
                f"Run {run_id} previously failed at '{run['current_step']}'. "
                "Create a new request once the underlying issue is resolved."
            ),
        )

    if status == "PAUSED":
        with db_session(db_path) as conn:
            conn.execute(
                """
                UPDATE registration_runs
                SET run_status = 'IN_PROGRESS', updated_at = ?
                WHERE run_id = ?
                """,
                (utc_now_iso(), run_id),
            )

    if auto_complete:
        return run_all_steps(run_id, db_path=db_path)

    return _build_snapshot(
        run_id,
        db_path=db_path,
        action="resumed",
        message=f"Run {run_id} resumed at step '{run['current_step']}'.",
    )
