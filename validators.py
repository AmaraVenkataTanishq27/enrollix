"""Deterministic validation checks for the Enrollix course registration workflow."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from typing import Any, Callable

STEP_ORDER: tuple[str, ...] = (
    "student_verification",
    "prerequisite_verification",
    "fee_verification",
    "seat_availability",
    "timetable_conflict",
)

STEP_LABELS: dict[str, str] = {
    "student_verification": "1. Student Verification",
    "prerequisite_verification": "2. Prerequisite Verification",
    "fee_verification": "3. Fee Status Verification",
    "seat_availability": "4. Seat Availability",
    "timetable_conflict": "5. Timetable Conflict Detection",
}


@dataclass(frozen=True)
class ValidationResult:
    """Structured outcome returned by every deterministic validation step."""

    step_name: str
    passed: bool
    message: str
    details: dict[str, Any] = field(default_factory=dict)

    @property
    def step_status(self) -> str:
        return "PASSED" if self.passed else "FAILED"


def _slots_overlap(slot_a: sqlite3.Row, slot_b: sqlite3.Row) -> bool:
    """Return True when two course schedule slots share a day and overlap in time."""
    if slot_a["day_of_week"].strip().lower() != slot_b["day_of_week"].strip().lower():
        return False
    return slot_a["start_time"] < slot_b["end_time"] and slot_b["start_time"] < slot_a["end_time"]


def validate_student(
    conn: sqlite3.Connection, student_id: str, course_code: str
) -> ValidationResult:
    """Step 1: Verify that the student ID exists in the students table."""
    row = conn.execute(
        "SELECT student_id, student_name, fee_status FROM students WHERE student_id = ?",
        (student_id,),
    ).fetchone()
    if row is None:
        return ValidationResult(
            step_name="student_verification",
            passed=False,
            message=f"Student '{student_id}' was not found in student records.",
            details={"student_id": student_id},
        )
    return ValidationResult(
        step_name="student_verification",
        passed=True,
        message=f"Student verified: {row['student_name']} ({row['student_id']}).",
        details=dict(row),
    )


def validate_prerequisite(
    conn: sqlite3.Connection, student_id: str, course_code: str
) -> ValidationResult:
    """Step 2: Verify course exists and student completed its required prerequisite."""
    course = conn.execute(
        "SELECT course_code, course_name, prerequisite FROM courses WHERE course_code = ?",
        (course_code,),
    ).fetchone()
    if course is None:
        return ValidationResult(
            step_name="prerequisite_verification",
            passed=False,
            message=f"Course '{course_code}' was not found in the course catalog.",
            details={"course_code": course_code},
        )

    prereq = (course["prerequisite"] or "").strip()
    if not prereq or prereq.lower() == "none":
        return ValidationResult(
            step_name="prerequisite_verification",
            passed=True,
            message=f"No prerequisite required for {course_code} ({course['course_name']}).",
            details={"course_code": course_code, "prerequisite": None},
        )

    completed = conn.execute(
        """
        SELECT 1 FROM student_completed_courses
        WHERE student_id = ? AND course_code = ?
        """,
        (student_id, prereq),
    ).fetchone()

    if completed is None:
        return ValidationResult(
            step_name="prerequisite_verification",
            passed=False,
            message=(
                f"Missing required prerequisite '{prereq}' for {course_code} "
                f"({course['course_name']})."
            ),
            details={"course_code": course_code, "required_prerequisite": prereq},
        )

    return ValidationResult(
        step_name="prerequisite_verification",
        passed=True,
        message=f"Prerequisite '{prereq}' completed by student {student_id}.",
        details={"course_code": course_code, "required_prerequisite": prereq},
    )


def validate_fee_status(
    conn: sqlite3.Connection, student_id: str, course_code: str
) -> ValidationResult:
    """Step 3: Verify that the student's fee_status is 'Paid'."""
    row = conn.execute(
        "SELECT student_id, student_name, fee_status FROM students WHERE student_id = ?",
        (student_id,),
    ).fetchone()
    if row is None:
        return ValidationResult(
            step_name="fee_verification",
            passed=False,
            message=f"Student '{student_id}' not found during fee verification.",
            details={"student_id": student_id},
        )

    if row["fee_status"] != "Paid":
        return ValidationResult(
            step_name="fee_verification",
            passed=False,
            message=(
                f"Fee clearance failed for {row['student_name']} ({student_id}): "
                f"current fee_status is '{row['fee_status']}'."
            ),
            details={"student_id": student_id, "fee_status": row["fee_status"]},
        )

    return ValidationResult(
        step_name="fee_verification",
        passed=True,
        message=f"Fee status verified as 'Paid' for student {student_id}.",
        details={"student_id": student_id, "fee_status": row["fee_status"]},
    )


def validate_seat_availability(
    conn: sqlite3.Connection, student_id: str, course_code: str
) -> ValidationResult:
    """Step 4: Verify that the requested course has available_seats > 0."""
    course = conn.execute(
        "SELECT course_code, course_name, available_seats FROM courses WHERE course_code = ?",
        (course_code,),
    ).fetchone()
    if course is None:
        return ValidationResult(
            step_name="seat_availability",
            passed=False,
            message=f"Course '{course_code}' was not found during seat check.",
            details={"course_code": course_code},
        )

    seats = int(course["available_seats"])
    if seats <= 0:
        return ValidationResult(
            step_name="seat_availability",
            passed=False,
            message=f"No seats available for {course_code} ({course['course_name']}); 0 seats left.",
            details={"course_code": course_code, "available_seats": seats},
        )

    return ValidationResult(
        step_name="seat_availability",
        passed=True,
        message=f"Seat check passed: {seats} seat(s) available in {course_code}.",
        details={"course_code": course_code, "available_seats": seats},
    )


def validate_timetable_conflict(
    conn: sqlite3.Connection, student_id: str, course_code: str
) -> ValidationResult:
    """Step 5: Verify no duplicate enrollment and no timetable clash with registered courses."""
    existing_same = conn.execute(
        """
        SELECT registration_id FROM course_registrations
        WHERE student_id = ? AND course_code = ? AND registration_status = 'CONFIRMED'
        """,
        (student_id, course_code),
    ).fetchone()
    if existing_same is not None:
        return ValidationResult(
            step_name="timetable_conflict",
            passed=False,
            message=(
                f"Student {student_id} is already registered for {course_code} "
                f"(Registration {existing_same['registration_id']})."
            ),
            details={"duplicate_registration_id": existing_same["registration_id"]},
        )

    target_slots = conn.execute(
        """
        SELECT day_of_week, start_time, end_time
        FROM course_schedule
        WHERE course_code = ?
        """,
        (course_code,),
    ).fetchall()

    registered_slots = conn.execute(
        """
        SELECT cr.course_code, c.course_name, cs.day_of_week, cs.start_time, cs.end_time
        FROM course_registrations cr
        JOIN courses c ON c.course_code = cr.course_code
        JOIN course_schedule cs ON cs.course_code = cr.course_code
        WHERE cr.student_id = ? AND cr.registration_status = 'CONFIRMED'
        """,
        (student_id,),
    ).fetchall()

    conflicts: list[dict[str, str]] = []
    for target in target_slots:
        for existing in registered_slots:
            if _slots_overlap(target, existing):
                conflicts.append(
                    {
                        "conflicting_course": existing["course_code"],
                        "conflicting_course_name": existing["course_name"],
                        "day_of_week": existing["day_of_week"],
                        "existing_window": f"{existing['start_time']}-{existing['end_time']}",
                        "requested_window": f"{target['start_time']}-{target['end_time']}",
                    }
                )

    if conflicts:
        first = conflicts[0]
        return ValidationResult(
            step_name="timetable_conflict",
            passed=False,
            message=(
                f"Timetable conflict on {first['day_of_week']}: {course_code} "
                f"({first['requested_window']}) overlaps with registered course "
                f"{first['conflicting_course']} ({first['existing_window']})."
            ),
            details={"conflicts": conflicts},
        )

    return ValidationResult(
        step_name="timetable_conflict",
        passed=True,
        message=f"No timetable conflicts found for {student_id} with {course_code}.",
        details={"checked_slots": len(target_slots)},
    )


VALIDATOR_REGISTRY: dict[
    str, Callable[[sqlite3.Connection, str, str], ValidationResult]
] = {
    "student_verification": validate_student,
    "prerequisite_verification": validate_prerequisite,
    "fee_verification": validate_fee_status,
    "seat_availability": validate_seat_availability,
    "timetable_conflict": validate_timetable_conflict,
}
