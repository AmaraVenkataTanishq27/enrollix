"""Optional AI explanation layer with clearly labelled Mock Mode fallback.

This module never makes eligibility decisions or modifies registration data;
it only summarizes deterministic SQLite validation outcomes for users.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any

from dotenv import load_dotenv

load_dotenv()


def get_ai_config() -> dict[str, Any]:
    """Read AI configuration from environment variables without hard-coded secrets."""
    mode = os.getenv("AI_MODE", "mock").strip().lower() or "mock"
    api_key = os.getenv("LLM_API_KEY", "").strip()
    base_url = os.getenv("LLM_API_BASE_URL", "https://api.openai.com/v1").strip().rstrip("/")
    model = os.getenv("LLM_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini"
    try:
        timeout = float(os.getenv("LLM_TIMEOUT_SECONDS", "10"))
    except ValueError:
        timeout = 10.0

    is_live_ready = mode == "live" and bool(api_key) and bool(base_url)
    return {
        "requested_mode": mode,
        "is_live_ready": is_live_ready,
        "api_key": api_key,
        "base_url": base_url,
        "model": model,
        "timeout": timeout,
        "mode_label": (
            f"Live LLM Mode ({model})"
            if is_live_ready
            else "Mock AI Mode (Deterministic Explainer)"
        ),
    }


def _mock_explanation(
    run: dict[str, Any],
    steps: list[dict[str, Any]],
    student: dict[str, Any] | None = None,
    course: dict[str, Any] | None = None,
) -> tuple[str, str]:
    """Generate a deterministic, transparent explanation grounded in SQLite results."""
    status = run["run_status"]
    student_label = (
        f"{student['student_name']} ({run['student_id']})"
        if student
        else run["student_id"]
    )
    course_label = (
        f"{course['course_code']} — {course['course_name']}"
        if course
        else run["course_code"]
    )
    passed_count = sum(1 for s in steps if s["step_status"] == "PASSED")
    failed_step = next((s for s in steps if s["step_status"] == "FAILED"), None)

    if status == "COMPLETED":
        return (
            f"Registration for {student_label} into {course_label} is complete. "
            f"All {passed_count} deterministic checks passed, explicit confirmation was recorded, "
            "and one seat was atomically deducted.",
            "No further action required. Review the Registration History or Enrolled Records tab.",
        )

    if status == "PENDING_APPROVAL":
        return (
            f"{student_label} passed all 5 eligibility checks for {course_label} "
            "(identity, prerequisite, fee clearance, seat availability, and timetable). "
            "No seat has been deducted yet because explicit student confirmation is required.",
            "Review the summary and click 'Confirm Registration' to finalize, or 'Reject' to cancel.",
        )

    if status == "PAUSED":
        return (
            f"Workflow run {run['run_id']} for {student_label} → {course_label} is paused "
            f"with {passed_count} step(s) saved in SQLite. Next pending step: '{run['current_step']}'.",
            "Click 'Resume Workflow' to continue from the saved checkpoint without repeating completed checks.",
        )

    if status == "REJECTED":
        return (
            f"Although {student_label} passed eligibility checks for {course_label}, "
            "the confirmation gate was declined. No registration or seat deduction occurred.",
            "Submit a new registration request if the student later decides to enroll.",
        )

    if status == "FAILED" and failed_step:
        step_name = failed_step["step_name"]
        advice_map = {
            "student_verification": "Verify the student ID exists in the student registry and retry.",
            "prerequisite_verification": "Complete the required prerequisite or select an introductory elective such as CS303.",
            "fee_verification": "Clear outstanding semester fees so fee_status becomes 'Paid', then submit a new request.",
            "seat_availability": "Choose another elective with open seats or wait for a seat opening.",
            "timetable_conflict": "Select a course whose meeting schedule does not overlap existing confirmed courses.",
        }
        return (
            f"Workflow stopped at '{step_name}' after {passed_count} passed step(s): "
            f"{failed_step['result_message']}",
            advice_map.get(step_name, "Resolve the reported validation issue and create a new request."),
        )

    return (
        f"Workflow run {run['run_id']} is currently {status} at step '{run['current_step']}' "
        f"({passed_count} step(s) completed).",
        "Continue advancing or pausing the workflow from the Workflow Monitor.",
    )


def _call_live_llm(
    config: dict[str, Any],
    run: dict[str, Any],
    steps: list[dict[str, Any]],
    student: dict[str, Any] | None,
    course: dict[str, Any] | None,
) -> tuple[str, str]:
    """Call an OpenAI-compatible chat completions endpoint to summarize persisted state."""
    payload = {
        "model": config["model"],
        "temperature": 0.2,
        "max_tokens": 220,
        "messages": [
            {
                "role": "system",
                "content": (
                    "You are Enrollix's academic advising assistant. Summarize the exact "
                    "deterministic SQLite validation results concisely in two short paragraphs: "
                    "1) Summary of status, 2) Recommended next action. Never override rules."
                ),
            },
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "run": run,
                        "student": student,
                        "course": course,
                        "steps": steps,
                    },
                    indent=2,
                ),
            },
        ],
    }

    req = urllib.request.Request(
        url=f"{config['base_url']}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {config['api_key']}",
        },
        method="POST",
    )

    with urllib.request.urlopen(req, timeout=config["timeout"]) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    text = data["choices"][0]["message"]["content"].strip()
    parts = [p.strip() for p in text.split("\n\n", 1) if p.strip()]
    summary = parts[0] if parts else text
    recommendation = parts[1] if len(parts) > 1 else "Follow the workflow action controls below."
    return summary, recommendation


def generate_run_explanation(
    run: dict[str, Any],
    steps: list[dict[str, Any]],
    student: dict[str, Any] | None = None,
    course: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Return an AI or clearly labelled Mock AI explanation for a workflow run."""
    config = get_ai_config()

    if config["is_live_ready"]:
        try:
            summary, recommendation = _call_live_llm(config, run, steps, student, course)
            return {
                "mode_label": config["mode_label"],
                "is_mock": False,
                "fallback_used": False,
                "summary": summary,
                "recommendation": recommendation,
            }
        except (urllib.error.URLError, TimeoutError, KeyError, IndexError, ValueError, OSError) as exc:
            summary, recommendation = _mock_explanation(run, steps, student, course)
            return {
                "mode_label": "Mock AI Mode (Fallback — Live LLM Unavailable)",
                "is_mock": True,
                "fallback_used": True,
                "fallback_reason": str(exc),
                "summary": summary,
                "recommendation": recommendation,
            }

    summary, recommendation = _mock_explanation(run, steps, student, course)
    return {
        "mode_label": config["mode_label"],
        "is_mock": True,
        "fallback_used": False,
        "summary": summary,
        "recommendation": recommendation,
    }
