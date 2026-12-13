"""SQLite persistence layer for the Enrollix course registration workflow."""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = BASE_DIR / "course_registration.db"
SEED_SQL_PATH = BASE_DIR / "data" / "seed_data.sql"

SCHEMA_SQL = """
-- Mandatory Table 1: students
CREATE TABLE IF NOT EXISTS students (
    student_id TEXT PRIMARY KEY,
    student_name TEXT NOT NULL,
    fee_status TEXT NOT NULL CHECK (fee_status IN ('Paid', 'Unpaid'))
);

-- Mandatory Table 2: courses
CREATE TABLE IF NOT EXISTS courses (
    course_code TEXT PRIMARY KEY,
    course_name TEXT NOT NULL,
    prerequisite TEXT,
    available_seats INTEGER NOT NULL CHECK (available_seats >= 0)
);

-- Mandatory Table 3: registration_runs
-- Note: student_id and course_code logically reference students and courses,
-- without strict FK enforcement so unknown student/course attempts (TC-07/TC-08)
-- can be recorded as FAILED runs with audit trail in run_steps.
CREATE TABLE IF NOT EXISTS registration_runs (
    run_id TEXT PRIMARY KEY,
    student_id TEXT NOT NULL,
    course_code TEXT NOT NULL,
    current_step TEXT NOT NULL,
    run_status TEXT NOT NULL CHECK (
        run_status IN (
            'IN_PROGRESS',
            'PAUSED',
            'PENDING_APPROVAL',
            'COMPLETED',
            'FAILED',
            'REJECTED'
        )
    ),
    pending_approval INTEGER NOT NULL DEFAULT 0 CHECK (pending_approval IN (0, 1)),
    updated_at TEXT NOT NULL
);

-- Mandatory Table 4: run_steps
CREATE TABLE IF NOT EXISTS run_steps (
    step_id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    step_name TEXT NOT NULL,
    step_status TEXT NOT NULL CHECK (step_status IN ('PASSED', 'FAILED', 'PENDING')),
    result_message TEXT NOT NULL,
    FOREIGN KEY (run_id) REFERENCES registration_runs(run_id) ON DELETE CASCADE,
    UNIQUE (run_id, step_name)
);

-- Supporting Table 1: student_completed_courses
CREATE TABLE IF NOT EXISTS student_completed_courses (
    student_id TEXT NOT NULL,
    course_code TEXT NOT NULL,
    PRIMARY KEY (student_id, course_code),
    FOREIGN KEY (student_id) REFERENCES students(student_id) ON DELETE CASCADE
);

-- Supporting Table 2: course_schedule
CREATE TABLE IF NOT EXISTS course_schedule (
    schedule_id INTEGER PRIMARY KEY AUTOINCREMENT,
    course_code TEXT NOT NULL,
    day_of_week TEXT NOT NULL,
    start_time TEXT NOT NULL,
    end_time TEXT NOT NULL,
    FOREIGN KEY (course_code) REFERENCES courses(course_code) ON DELETE CASCADE
);

-- Supporting Table 3: course_registrations
CREATE TABLE IF NOT EXISTS course_registrations (
    registration_id TEXT PRIMARY KEY,
    student_id TEXT NOT NULL,
    course_code TEXT NOT NULL,
    registered_at TEXT NOT NULL,
    registration_status TEXT NOT NULL CHECK (registration_status IN ('CONFIRMED', 'CANCELLED')),
    FOREIGN KEY (student_id) REFERENCES students(student_id),
    FOREIGN KEY (course_code) REFERENCES courses(course_code),
    UNIQUE (student_id, course_code)
);

CREATE INDEX IF NOT EXISTS idx_runs_status ON registration_runs(run_status);
CREATE INDEX IF NOT EXISTS idx_runs_student ON registration_runs(student_id);
CREATE INDEX IF NOT EXISTS idx_steps_run_id ON run_steps(run_id);
"""


def resolve_db_path(db_path: str | Path | None = None) -> Path:
    """Return the resolved database file path."""
    if db_path is not None:
        return Path(db_path)
    env_path = os.getenv("ENROLLIX_DB_PATH")
    if env_path:
        return Path(env_path)
    return DEFAULT_DB_PATH


def utc_now_iso() -> str:
    """Return current UTC timestamp in consistent ISO 8601 format."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def get_connection(
    db_path: str | Path | None = None,
    isolation_level: str | None = "",
) -> sqlite3.Connection:
    """Open a configured SQLite connection with row access and FK enforcement."""
    target = resolve_db_path(db_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(
        str(target),
        timeout=15.0,
        isolation_level=isolation_level,
        check_same_thread=False,
    )
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


@contextmanager
def db_session(db_path: str | Path | None = None) -> Iterator[sqlite3.Connection]:
    """Context manager for safe read/write SQLite operations."""
    conn = get_connection(db_path=db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: str | Path | None = None, seed: bool = True) -> Path:
    """Create database tables if missing and seed initial sample data if empty."""
    target = resolve_db_path(db_path)
    with db_session(target) as conn:
        conn.executescript(SCHEMA_SQL)
        if seed:
            row = conn.execute("SELECT COUNT(*) AS cnt FROM students").fetchone()
            if row["cnt"] == 0 and SEED_SQL_PATH.exists():
                seed_sql = SEED_SQL_PATH.read_text(encoding="utf-8")
                conn.executescript(seed_sql)
    return target


def reset_db(db_path: str | Path | None = None) -> Path:
    """Clear all runtime and sample data and restore the baseline seed fixtures."""
    target = resolve_db_path(db_path)
    with db_session(target) as conn:
        conn.executescript(
            """
            DROP TABLE IF EXISTS run_steps;
            DROP TABLE IF EXISTS registration_runs;
            DROP TABLE IF EXISTS course_registrations;
            DROP TABLE IF EXISTS course_schedule;
            DROP TABLE IF EXISTS student_completed_courses;
            DROP TABLE IF EXISTS courses;
            DROP TABLE IF EXISTS students;
            """
        )
    return init_db(target, seed=True)


def _rows_to_dicts(rows: list[sqlite3.Row]) -> list[dict[str, Any]]:
    return [dict(row) for row in rows]


def get_student(student_id: str, db_path: str | Path | None = None) -> dict[str, Any] | None:
    """Fetch a single student record by ID."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT student_id, student_name, fee_status FROM students WHERE student_id = ?",
            (student_id,),
        ).fetchone()
        return dict(row) if row else None


def get_all_students(db_path: str | Path | None = None) -> list[dict[str, Any]]:
    """Return all students ordered by student_id."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT student_id, student_name, fee_status FROM students ORDER BY student_id"
        ).fetchall()
        return _rows_to_dicts(rows)


def get_course(course_code: str, db_path: str | Path | None = None) -> dict[str, Any] | None:
    """Fetch a single course record by course code."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT course_code, course_name, prerequisite, available_seats "
            "FROM courses WHERE course_code = ?",
            (course_code,),
        ).fetchone()
        return dict(row) if row else None


def get_all_courses(db_path: str | Path | None = None) -> list[dict[str, Any]]:
    """Return all courses ordered by course_code."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT course_code, course_name, prerequisite, available_seats "
            "FROM courses ORDER BY course_code"
        ).fetchall()
        return _rows_to_dicts(rows)


def get_student_completed_courses(
    student_id: str, db_path: str | Path | None = None
) -> list[str]:
    """Return completed course codes for a given student."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT course_code FROM student_completed_courses "
            "WHERE student_id = ? ORDER BY course_code",
            (student_id,),
        ).fetchall()
        return [row["course_code"] for row in rows]


def get_course_schedule(
    course_code: str, db_path: str | Path | None = None
) -> list[dict[str, Any]]:
    """Return scheduled meeting slots for a course."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT day_of_week, start_time, end_time FROM course_schedule "
            "WHERE course_code = ? ORDER BY schedule_id",
            (course_code,),
        ).fetchall()
        return _rows_to_dicts(rows)


def get_all_schedules(db_path: str | Path | None = None) -> list[dict[str, Any]]:
    """Return all course schedules joined with course names."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT cs.course_code, c.course_name, cs.day_of_week, cs.start_time, cs.end_time
            FROM course_schedule cs
            JOIN courses c ON c.course_code = cs.course_code
            ORDER BY cs.course_code, cs.schedule_id
            """
        ).fetchall()
        return _rows_to_dicts(rows)


def get_run(run_id: str, db_path: str | Path | None = None) -> dict[str, Any] | None:
    """Fetch a single registration run by run_id."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT run_id, student_id, course_code, current_step,
                   run_status, pending_approval, updated_at
            FROM registration_runs
            WHERE run_id = ?
            """,
            (run_id,),
        ).fetchone()
        return dict(row) if row else None


def get_run_steps(run_id: str, db_path: str | Path | None = None) -> list[dict[str, Any]]:
    """Fetch all recorded validation steps for a run in execution order."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT step_id, run_id, step_name, step_status, result_message
            FROM run_steps
            WHERE run_id = ?
            ORDER BY step_id ASC
            """,
            (run_id,),
        ).fetchall()
        return _rows_to_dicts(rows)


def list_runs(
    status_filter: str | None = None,
    search_query: str | None = None,
    db_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """List registration runs with optional status and text search filtering."""
    query = (
        "SELECT run_id, student_id, course_code, current_step, "
        "run_status, pending_approval, updated_at "
        "FROM registration_runs WHERE 1=1"
    )
    params: list[Any] = []

    if status_filter and status_filter != "ALL":
        query += " AND run_status = ?"
        params.append(status_filter)

    if search_query and search_query.strip():
        like = f"%{search_query.strip()}%"
        query += " AND (run_id LIKE ? OR student_id LIKE ? OR course_code LIKE ?)"
        params.extend([like, like, like])

    query += " ORDER BY updated_at DESC, rowid DESC"

    with get_connection(db_path) as conn:
        rows = conn.execute(query, params).fetchall()
        return _rows_to_dicts(rows)


def get_all_registrations(db_path: str | Path | None = None) -> list[dict[str, Any]]:
    """Return all course registrations joined with student and course names."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT cr.registration_id, cr.student_id, s.student_name,
                   cr.course_code, c.course_name, cr.registered_at, cr.registration_status
            FROM course_registrations cr
            JOIN students s ON s.student_id = cr.student_id
            JOIN courses c ON c.course_code = cr.course_code
            ORDER BY cr.registered_at DESC, cr.registration_id DESC
            """
        ).fetchall()
        return _rows_to_dicts(rows)


def get_status_counts(db_path: str | Path | None = None) -> dict[str, int]:
    """Return counts of registration runs grouped by run_status."""
    counts = {
        "TOTAL": 0,
        "IN_PROGRESS": 0,
        "PAUSED": 0,
        "PENDING_APPROVAL": 0,
        "COMPLETED": 0,
        "FAILED": 0,
        "REJECTED": 0,
    }
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT run_status, COUNT(*) AS cnt FROM registration_runs GROUP BY run_status"
        ).fetchall()
        for row in rows:
            status = row["run_status"]
            cnt = int(row["cnt"])
            counts[status] = cnt
            counts["TOTAL"] += cnt
    return counts


if __name__ == "__main__":
    db_file = init_db()
    print(f"Database initialized at: {db_file}")
