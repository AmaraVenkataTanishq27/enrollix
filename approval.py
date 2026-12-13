"""Human-in-the-loop approval and atomic registration commit logic."""

from __future__ import annotations

import sqlite3
import uuid
from pathlib import Path
from typing import Any, Callable

from database import (
    get_connection,
    get_course,
    get_course_schedule,
    get_run,
    get_run_steps,
    get_student,
    utc_now_iso,
)
from validators import (
    validate_fee_status,
    validate_seat_availability,
    validate_timetable_conflict,
)


class ApprovalError(Exception):
    """Raised when an approval or rejection action cannot proceed."""


def get_approval_summary(
    run_id: str, db_path: str | Path | None = None
) -> dict[str, Any] | None:
    """Gather persisted run, student, course, schedule, and step data for approval."""
    run = get_run(run_id, db_path=db_path)
    if run is None:
        return None
    return {
        "run": run,
        "student": get_student(run["student_id"], db_path=db_path),
        "course": get_course(run["course_code"], db_path=db_path),
        "schedule": get_course_schedule(run["course_code"], db_path=db_path),
        "steps": get_run_steps(run_id, db_path=db_path),
    }


def confirm_registration(
    run_id: str,
    db_path: str | Path | None = None,
    _pre_commit_hook: Callable[[sqlite3.Connection], None] | None = None,
) -> dict[str, Any]:
    """Recheck critical rules and commit registration + seat decrement in one transaction."""
    conn = get_connection(db_path=db_path, isolation_level=None)
    try:
        conn.execute("BEGIN IMMEDIATE;")
        run = conn.execute(
            "SELECT * FROM registration_runs WHERE run_id = ?",
            (run_id,),
        ).fetchone()
        if run is None:
            conn.execute("ROLLBACK;")
            raise ApprovalError(f"Registration run '{run_id}' does not exist.")

        status = run["run_status"]
        if status == "COMPLETED":
            existing_reg = conn.execute(
                """
                SELECT registration_id FROM course_registrations
                WHERE student_id = ? AND course_code = ? AND registration_status = 'CONFIRMED'
                """,
                (run["student_id"], run["course_code"]),
            ).fetchone()
            conn.execute("ROLLBACK;")
            return {
                "success": True,
                "idempotent": True,
                "registration_id": existing_reg["registration_id"] if existing_reg else None,
                "message": (
                    f"Run {run_id} is already COMPLETED. "
                    "No duplicate registration or seat deduction was performed."
                ),
                "run": get_run(run_id, db_path=db_path),
            }

        if status != "PENDING_APPROVAL" or int(run["pending_approval"]) != 1:
            conn.execute("ROLLBACK;")
            raise ApprovalError(
                f"Run {run_id} cannot be confirmed because its status is '{status}'."
            )

        student_id = run["student_id"]
        course_code = run["course_code"]

        # Recheck conditions that could have changed while waiting for confirmation
        for check in (validate_fee_status, validate_seat_availability, validate_timetable_conflict):
            recheck = check(conn, student_id, course_code)
            if not recheck.passed:
                now = utc_now_iso()
                recheck_msg = f"Confirmation recheck failed: {recheck.message}"
                conn.execute(
                    """
                    INSERT INTO run_steps (run_id, step_name, step_status, result_message)
                    VALUES (?, ?, 'FAILED', ?)
                    ON CONFLICT(run_id, step_name) DO UPDATE SET
                        step_status = 'FAILED',
                        result_message = excluded.result_message
                    """,
                    (run_id, recheck.step_name, recheck_msg),
                )
                conn.execute(
                    """
                    UPDATE registration_runs
                    SET current_step = ?,
                        run_status = 'FAILED',
                        pending_approval = 0,
                        updated_at = ?
                    WHERE run_id = ?
                    """,
                    (recheck.step_name, now, run_id),
                )
                conn.execute("COMMIT;")
                return {
                    "success": False,
                    "idempotent": False,
                    "registration_id": None,
                    "message": recheck_msg,
                    "run": get_run(run_id, db_path=db_path),
                }

        seat_cursor = conn.execute(
            """
            UPDATE courses
            SET available_seats = available_seats - 1
            WHERE course_code = ? AND available_seats > 0
            """,
            (course_code,),
        )
        if seat_cursor.rowcount != 1:
            conn.execute("ROLLBACK;")
            raise ApprovalError(f"Failed to reserve seat in {course_code}; no seats remaining.")

        reg_id = f"REG-{uuid.uuid4().hex[:8].upper()}"
        now = utc_now_iso()
        conn.execute(
            """
            INSERT INTO course_registrations (
                registration_id, student_id, course_code, registered_at, registration_status
            )
            VALUES (?, ?, ?, ?, 'CONFIRMED')
            """,
            (reg_id, student_id, course_code, now),
        )
        conn.execute(
            """
            UPDATE registration_runs
            SET current_step = 'completed',
                run_status = 'COMPLETED',
                pending_approval = 0,
                updated_at = ?
            WHERE run_id = ?
            """,
            (now, run_id),
        )

        if _pre_commit_hook is not None:
            _pre_commit_hook(conn)

        conn.execute("COMMIT;")
        return {
            "success": True,
            "idempotent": False,
            "registration_id": reg_id,
            "message": (
                f"Registration {reg_id} confirmed for {student_id} in {course_code}. "
                "1 seat deducted atomically."
            ),
            "run": get_run(run_id, db_path=db_path),
        }
    except Exception:
        try:
            if conn.in_transaction:
                conn.execute("ROLLBACK;")
        except sqlite3.Error:
            pass
        raise
    finally:
        conn.close()


def reject_registration(run_id: str, db_path: str | Path | None = None) -> dict[str, Any]:
    """Reject a pending approval run without creating a registration or changing seat counts."""
    conn = get_connection(db_path=db_path, isolation_level=None)
    try:
        conn.execute("BEGIN IMMEDIATE;")
        run = conn.execute(
            "SELECT * FROM registration_runs WHERE run_id = ?",
            (run_id,),
        ).fetchone()
        if run is None:
            conn.execute("ROLLBACK;")
            raise ApprovalError(f"Registration run '{run_id}' does not exist.")

        if run["run_status"] == "REJECTED":
            conn.execute("ROLLBACK;")
            return {
                "success": True,
                "idempotent": True,
                "message": f"Run {run_id} was already REJECTED.",
                "run": get_run(run_id, db_path=db_path),
            }

        if run["run_status"] != "PENDING_APPROVAL":
            conn.execute("ROLLBACK;")
            raise ApprovalError(
                f"Only PENDING_APPROVAL runs can be rejected (current status: '{run['run_status']}')."
            )

        conn.execute(
            """
            UPDATE registration_runs
            SET current_step = 'rejected',
                run_status = 'REJECTED',
                pending_approval = 0,
                updated_at = ?
            WHERE run_id = ?
            """,
            (utc_now_iso(), run_id),
        )
        conn.execute("COMMIT;")
        return {
            "success": True,
            "idempotent": False,
            "message": f"Run {run_id} rejected by student. Seat availability remains unchanged.",
            "run": get_run(run_id, db_path=db_path),
        }
    except Exception:
        try:
            if conn.in_transaction:
                conn.execute("ROLLBACK;")
        except sqlite3.Error:
            pass
        raise
    finally:
        conn.close()
