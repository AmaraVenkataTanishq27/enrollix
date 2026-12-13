"""Enrollix — Controlled Course Registration Agentic Workflow (Streamlit UI)."""

from __future__ import annotations

import html
import streamlit as st

from ai_assistant import generate_run_explanation, get_ai_config
from approval import (
    ApprovalError,
    confirm_registration,
    get_approval_summary,
    reject_registration,
)
from database import (
    get_all_courses,
    get_all_registrations,
    get_all_schedules,
    get_all_students,
    get_course,
    get_run,
    get_run_steps,
    get_status_counts,
    get_student,
    get_student_completed_courses,
    init_db,
    list_runs,
    reset_db,
    resolve_db_path,
)
from validators import STEP_LABELS, STEP_ORDER
from workflow import (
    WorkflowError,
    create_run,
    execute_next_step,
    pause_run,
    resume_run,
    run_all_steps,
)

PAGES = (
    "Dashboard",
    "New Registration",
    "Workflow Monitor",
    "Approval",
    "Registration History",
)

HUMAN_STEP_NAMES = {
    "student_verification": "Student Check",
    "prerequisite_verification": "Prerequisite Check",
    "fee_verification": "Fee Check",
    "seat_availability": "Seat Availability",
    "timetable_conflict": "Timetable Check",
    "approval_pending": "Awaiting Approval",
    "completed": "Completed",
    "rejected": "Rejected",
}

STATUS_BADGE_STYLES = {
    "IN_PROGRESS": ("#DBEAFE", "#1D4ED8"),
    "PAUSED": ("#FEF3C7", "#B45309"),
    "PENDING_APPROVAL": ("#E0E7FF", "#4338CA"),
    "COMPLETED": ("#DCFCE7", "#15803D"),
    "FAILED": ("#FEE2E2", "#B91C1C"),
    "REJECTED": ("#F1F5F9", "#475569"),
    "PASSED": ("#DCFCE7", "#15803D"),
    "NOT_RUN": ("#F1F5F9", "#64748B"),
}


def inject_styles() -> None:
    """Apply clean styling for cards, badges, KPI tiles, and step pipelines."""
    st.markdown(
        """
        <style>
        .block-container {
            padding-top: 1.25rem;
            padding-bottom: 2.5rem;
            max-width: 1180px;
        }
        .enrollix-hero {
            background: linear-gradient(135deg, #0F172A 0%, #1E3A8A 100%);
            color: #FFFFFF;
            padding: 1.25rem 1.5rem;
            border-radius: 12px;
            margin-bottom: 1.15rem;
        }
        .enrollix-hero h1 {
            margin: 0;
            font-size: 1.65rem;
            font-weight: 700;
            color: #FFFFFF;
        }
        .enrollix-hero p {
            margin: 0.35rem 0 0 0;
            color: #CBD5E1;
            font-size: 0.95rem;
        }
        .kpi-card {
            background: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-radius: 10px;
            padding: 0.75rem 0.95rem;
            margin-bottom: 0.65rem;
        }
        .kpi-label {
            color: #64748B;
            font-size: 0.78rem;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.03em;
        }
        .kpi-value {
            color: #0F172A;
            font-size: 1.25rem;
            font-weight: 700;
            margin-top: 0.2rem;
            word-break: break-word;
        }
        .status-badge {
            display: inline-block;
            padding: 0.22rem 0.65rem;
            border-radius: 999px;
            font-size: 0.78rem;
            font-weight: 600;
            letter-spacing: 0.02em;
        }
        .step-card {
            background: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-radius: 10px;
            padding: 0.85rem 1rem;
            margin-bottom: 0.6rem;
        }
        .step-card-passed {
            border-left: 4px solid #16A34A;
        }
        .step-card-failed {
            border-left: 4px solid #DC2626;
        }
        .step-card-pending {
            border-left: 4px solid #94A3B8;
            background: #F8FAFC;
        }
        .ai-box {
            background: #F8FAFC;
            border: 1px solid #CBD5E1;
            border-left: 4px solid #2563EB;
            border-radius: 10px;
            padding: 1rem 1.15rem;
            margin: 0.85rem 0;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_badge(status: str) -> str:
    """Return an HTML status pill safely escaped."""
    bg, fg = STATUS_BADGE_STYLES.get(status, ("#F1F5F9", "#334155"))
    safe_status = html.escape(status.replace("_", " "))
    return (
        f"<span class='status-badge' style='background:{bg};color:{fg};'>"
        f"{safe_status}</span>"
    )


def render_kpi_card(label: str, value: str) -> None:
    """Render a non-truncating KPI card."""
    st.markdown(
        f"""
        <div class="kpi-card">
            <div class="kpi-label">{html.escape(label)}</div>
            <div class="kpi-value">{html.escape(value)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def navigate_to(
    page: str,
    run_id: str | None = None,
    flash: tuple[str, str] | None = None,
) -> None:
    """Queue a page navigation update, optionally select a run ID, and attach a flash banner."""
    st.session_state["pending_page"] = page
    if run_id is not None:
        st.session_state["selected_run_id"] = run_id
        st.session_state["sync_run_selection"] = True
    if flash is not None:
        st.session_state["flash_banner"] = flash


def render_top_nav(active_page: str) -> None:
    """Render an always-visible category bar so navigation works even with sidebar collapsed."""
    cols = st.columns(len(PAGES))
    for col, page_name in zip(cols, PAGES):
        is_current = page_name == active_page
        with col:
            if st.button(
                page_name,
                key=f"top_nav_{page_name}",
                type="primary" if is_current else "secondary",
                width="stretch",
            ):
                if not is_current:
                    navigate_to(page_name)
                    st.rerun()


def show_flash_banner() -> None:
    """Display and clear any queued cross-page flash message."""
    banner = st.session_state.pop("flash_banner", None)
    if not banner:
        return
    level, message = banner
    if level == "success":
        st.success(message)
    elif level == "warning":
        st.warning(message)
    elif level == "error":
        st.error(message)
    else:
        st.info(message)


def render_step_pipeline(steps: list[dict]) -> None:
    """Render all 5 ordered validation steps strictly from persisted SQLite step records."""
    step_by_name = {s["step_name"]: s for s in steps}
    for step_name in STEP_ORDER:
        label = STEP_LABELS[step_name]
        recorded = step_by_name.get(step_name)
        if recorded is None:
            badge = render_badge("NOT_RUN")
            msg = "Not executed yet."
            css_cls = "step-card step-card-pending"
        elif recorded["step_status"] == "PASSED":
            badge = render_badge("PASSED")
            msg = html.escape(recorded["result_message"])
            css_cls = "step-card step-card-passed"
        else:
            badge = render_badge("FAILED")
            msg = html.escape(recorded["result_message"])
            css_cls = "step-card step-card-failed"

        st.markdown(
            f"""
            <div class="{css_cls}">
                <div style="display:flex;justify-content:space-between;align-items:center;">
                    <strong>{html.escape(label)}</strong>
                    {badge}
                </div>
                <div style="margin-top:0.35rem;color:#334155;font-size:0.9rem;">{msg}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )


def render_ai_panel(run: dict, steps: list[dict]) -> None:
    """Render the clearly labelled AI / Mock AI explanation box."""
    student = get_student(run["student_id"])
    course = get_course(run["course_code"])
    explanation = generate_run_explanation(run, steps, student=student, course=course)

    mode_badge = (
        "<span class='status-badge' style='background:#FEF3C7;color:#92400E;'>"
        f"{html.escape(explanation['mode_label'])}</span>"
        if explanation["is_mock"]
        else "<span class='status-badge' style='background:#DCFCE7;color:#166534;'>"
        f"{html.escape(explanation['mode_label'])}</span>"
    )
    st.markdown(
        f"""
        <div class="ai-box">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:0.45rem;">
                <strong>AI Workflow Summary</strong>
                {mode_badge}
            </div>
            <div style="color:#1E293B;font-size:0.93rem;margin-bottom:0.4rem;">
                {html.escape(explanation['summary'])}
            </div>
            <div style="color:#475569;font-size:0.88rem;">
                <strong>Next step:</strong> {html.escape(explanation['recommendation'])}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_dashboard() -> None:
    """Dashboard page showing workflow counts, quick actions, and live catalog status."""
    st.markdown(
        """
        <div class="enrollix-hero">
            <h1>Enrollix — Course Registration Agentic Workflow</h1>
            <p>Deterministic 5-step validation, SQLite state persistence, pause/resume, and explicit student confirmation.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    counts = get_status_counts()
    cols = st.columns(6)
    metrics = [
        ("Total Runs", counts["TOTAL"]),
        ("Pending Approval", counts["PENDING_APPROVAL"]),
        ("Completed", counts["COMPLETED"]),
        ("Paused", counts["PAUSED"]),
        ("Failed", counts["FAILED"]),
        ("Rejected", counts["REJECTED"]),
    ]
    for col, (label, value) in zip(cols, metrics):
        col.metric(label, value)

    st.markdown("### Quick Actions")
    q1, q2, q3 = st.columns(3)
    with q1:
        if st.button("➕ Start New Registration", width="stretch", type="primary"):
            navigate_to("New Registration")
            st.rerun()
    with q2:
        pending_runs = list_runs(status_filter="PENDING_APPROVAL")
        if st.button(
            f"✅ Review Pending Approvals ({len(pending_runs)})",
            width="stretch",
        ):
            if pending_runs:
                navigate_to("Approval", pending_runs[0]["run_id"])
            else:
                navigate_to("Approval")
            st.rerun()
    with q3:
        paused_runs = list_runs(status_filter="PAUSED")
        if st.button(
            f"⏯️ Resume Paused Runs ({len(paused_runs)})",
            width="stretch",
        ):
            if paused_runs:
                navigate_to("Workflow Monitor", paused_runs[0]["run_id"])
            else:
                navigate_to("Workflow Monitor")
            st.rerun()

    left, right = st.columns([1.25, 1])
    with left:
        st.markdown("### Recent Workflow Runs")
        runs = list_runs()[:10]
        if not runs:
            st.info("No registration runs yet. Start one from 'New Registration'.")
        else:
            st.dataframe(
                [
                    {
                        "Run ID": r["run_id"],
                        "Student": r["student_id"],
                        "Course": r["course_code"],
                        "Status": r["run_status"],
                        "Current Step": HUMAN_STEP_NAMES.get(r["current_step"], r["current_step"]),
                        "Pending Approval": bool(r["pending_approval"]),
                        "Updated At": r["updated_at"],
                    }
                    for r in runs
                ],
                width="stretch",
                hide_index=True,
            )

    with right:
        st.markdown("### Live Elective Seat Inventory")
        courses = get_all_courses()
        st.dataframe(
            [
                {
                    "Code": c["course_code"],
                    "Course": c["course_name"],
                    "Prerequisite": c["prerequisite"] or "None",
                    "Seats": c["available_seats"],
                }
                for c in courses
            ],
            width="stretch",
            hide_index=True,
        )


def render_new_registration() -> None:
    """New Registration screen with directory picker, test presets, and custom ID entry."""
    st.header("New Elective Registration Request")
    st.caption(
        "Select a student and course from the directory, choose a test preset, or type custom IDs."
    )

    students = get_all_students()
    courses = get_all_courses()
    student_map = {s["student_id"]: s for s in students}
    course_map = {c["course_code"]: c for c in courses}

    presets = {
        "TC-01: Successful Eligibility (S101 → CS301)": ("S101", "CS301"),
        "TC-02: Missing Prerequisite (S103 → CS301)": ("S103", "CS301"),
        "TC-03: Unpaid Fees (S102 → CS301)": ("S102", "CS301"),
        "TC-04: Zero Available Seats (S104 → CS304)": ("S104", "CS304"),
        "TC-05: Timetable Conflict (S105 → CS303)": ("S105", "CS303"),
        "TC-06: Pause & Resume Demo (S101 → CS305)": ("S101", "CS305"),
        "TC-07: Unknown Student ID (S999 → CS301)": ("S999", "CS301"),
        "TC-08: Unknown Course Code (S101 → CS999)": ("S101", "CS999"),
    }

    input_mode = st.radio(
        "Input Method",
        options=[
            "Pick Student & Course from Directory",
            "Quick Test Scenario Preset",
            "Enter Custom Student ID / Course Code",
        ],
        horizontal=True,
    )

    default_student = ""
    default_course = ""
    if input_mode == "Pick Student & Course from Directory":
        d1, d2 = st.columns(2)
        with d1:
            chosen_student = st.selectbox(
                "Student",
                options=[s["student_id"] for s in students],
                format_func=lambda sid: (
                    f"{sid} — {student_map[sid]['student_name']} ({student_map[sid]['fee_status']})"
                ),
            )
            default_student = chosen_student
        with d2:
            chosen_course = st.selectbox(
                "Preferred Course",
                options=[c["course_code"] for c in courses],
                format_func=lambda code: (
                    f"{code} — {course_map[code]['course_name']} "
                    f"({course_map[code]['available_seats']} seats, Prereq: {course_map[code]['prerequisite'] or 'None'})"
                ),
            )
            default_course = chosen_course
    elif input_mode == "Quick Test Scenario Preset":
        selected_preset = st.selectbox(
            "Test Scenario Preset",
            options=list(presets.keys()),
        )
        default_student, default_course = presets[selected_preset]

    with st.form("new_registration_form"):
        if input_mode == "Enter Custom Student ID / Course Code":
            c1, c2 = st.columns(2)
            with c1:
                student_id = st.text_input(
                    "Student ID",
                    value="",
                    placeholder="e.g., S101 or S999",
                )
            with c2:
                course_code = st.text_input(
                    "Preferred Course Code",
                    value="",
                    placeholder="e.g., CS301 or CS999",
                )
        else:
            student_id = default_student
            course_code = default_course
            st.info(f"Selected Request: **{student_id}** → **{course_code}**")

        exec_mode = st.radio(
            "Workflow Execution Mode",
            options=[
                "Auto-Run All 5 Validations",
                "Step-by-Step Mode (start at Step 1 for manual Pause/Resume)",
                "Run First 2 Steps & Pause Automatically",
            ],
            index=0,
        )

        submitted = st.form_submit_button("Start Registration Workflow", type="primary")

    if submitted:
        try:
            created = create_run(student_id, course_code)
            run_id = created["run"]["run_id"]
            if exec_mode == "Auto-Run All 5 Validations":
                snapshot = run_all_steps(run_id)
            elif exec_mode == "Run First 2 Steps & Pause Automatically":
                snapshot = run_all_steps(run_id, stop_after_steps=2)
            else:
                snapshot = created

            run = snapshot["run"]
            status = run["run_status"]

            if status == "PENDING_APPROVAL":
                navigate_to(
                    "Approval",
                    run_id,
                    flash=(
                        "success",
                        f"Run {run_id} ({run['student_id']} → {run['course_code']}) passed all 5 checks! "
                        "Review and click Confirm Registration below.",
                    ),
                )
            elif status == "FAILED":
                step_label = HUMAN_STEP_NAMES.get(run["current_step"], run["current_step"])
                navigate_to(
                    "Workflow Monitor",
                    run_id,
                    flash=(
                        "error",
                        f"Run {run_id} ({run['student_id']} → {run['course_code']}) stopped at "
                        f"'{step_label}': {snapshot.get('message', '')}",
                    ),
                )
            elif status == "PAUSED":
                navigate_to(
                    "Workflow Monitor",
                    run_id,
                    flash=(
                        "warning",
                        f"Run {run_id} paused in SQLite after 2 steps. Click Resume when ready.",
                    ),
                )
            else:
                navigate_to(
                    "Workflow Monitor",
                    run_id,
                    flash=(
                        "info",
                        f"Run {run_id} created in Step-by-Step mode. Use Execute Next Step or Pause below.",
                    ),
                )
            st.rerun()
        except WorkflowError as exc:
            st.error(f"Input rejected: {exc}")

    with st.expander(f"Reference: Seeded Students ({len(students)}), Courses ({len(courses)}) & Schedules", expanded=False):
        r1, r2 = st.columns(2)
        with r1:
            st.markdown("**Students**")
            st.dataframe(
                [
                    {
                        **s,
                        "completed": ", ".join(get_student_completed_courses(s["student_id"])) or "None",
                    }
                    for s in students
                ],
                width="stretch",
                hide_index=True,
            )
        with r2:
            st.markdown("**Courses**")
            st.dataframe(courses, width="stretch", hide_index=True)
        st.markdown("**Course Schedules**")
        st.dataframe(get_all_schedules(), width="stretch", hide_index=True)


def _sync_selectbox_key(key: str, options: list[str], preferred_id: str | None) -> None:
    """Keep a selectbox session state synchronized when navigated programmatically."""
    if not options:
        return
    should_sync = st.session_state.pop("sync_run_selection", False)
    if should_sync and preferred_id in options:
        st.session_state[key] = preferred_id
    elif key not in st.session_state or st.session_state[key] not in options:
        st.session_state[key] = preferred_id if preferred_id in options else options[0]


def render_workflow_monitor() -> None:
    """Workflow Monitor screen showing SQLite-persisted run state, step history, and pause/resume."""
    st.header("Workflow Monitor")

    all_runs = list_runs()
    if not all_runs:
        st.info("No workflow runs recorded yet. Create one on the 'New Registration' page.")
        return

    run_ids = [r["run_id"] for r in all_runs]
    _sync_selectbox_key("monitor_run_select", run_ids, st.session_state.get("selected_run_id"))

    selected_id = st.selectbox(
        "Select Workflow Run",
        options=run_ids,
        key="monitor_run_select",
        format_func=lambda rid: next(
            (
                f"{r['run_id']} | {r['student_id']} → {r['course_code']} | {r['run_status']}"
                for r in all_runs
                if r["run_id"] == rid
            ),
            rid,
        ),
    )
    st.session_state["selected_run_id"] = selected_id

    run = get_run(selected_id)
    steps = get_run_steps(selected_id)
    if run is None:
        st.error("Selected run could not be loaded from SQLite.")
        return

    m1, m2, m3, m4 = st.columns(4)
    with m1:
        render_kpi_card("Run ID", run["run_id"])
    with m2:
        render_kpi_card("Student → Course", f"{run['student_id']} → {run['course_code']}")
    with m3:
        render_kpi_card(
            "Current Step",
            HUMAN_STEP_NAMES.get(run["current_step"], run["current_step"]),
        )
    with m4:
        render_kpi_card("Pending Approval", "Yes" if run["pending_approval"] else "No")

    st.markdown(
        f"**Run Status:** {render_badge(run['run_status'])} &nbsp; "
        f"<span style='color:#64748B;font-size:0.85rem;'>Last updated: {html.escape(run['updated_at'])}</span>",
        unsafe_allow_html=True,
    )

    render_ai_panel(run, steps)

    st.markdown("### Controls")
    status = run["run_status"]
    if status == "IN_PROGRESS":
        c1, c2, c3 = st.columns(3)
        with c1:
            if st.button("▶ Execute Next Step", width="stretch", type="primary"):
                res = execute_next_step(selected_id)
                st.session_state["monitor_notice"] = res["message"]
                if res["run"]["run_status"] == "PENDING_APPROVAL":
                    navigate_to(
                        "Approval",
                        selected_id,
                        flash=("success", "All 5 validations passed! Ready for your confirmation."),
                    )
                st.rerun()
        with c2:
            if st.button("⏩ Run Remaining Steps", width="stretch"):
                res = run_all_steps(selected_id)
                st.session_state["monitor_notice"] = res["message"]
                if res["run"]["run_status"] == "PENDING_APPROVAL":
                    navigate_to(
                        "Approval",
                        selected_id,
                        flash=("success", "All 5 validations passed! Ready for your confirmation."),
                    )
                st.rerun()
        with c3:
            if st.button("⏸ Pause Workflow", width="stretch"):
                res = pause_run(selected_id)
                st.session_state["monitor_notice"] = res["message"]
                st.rerun()
    elif status == "PAUSED":
        c1, c2 = st.columns(2)
        with c1:
            if st.button("⏯ Resume & Complete Validations", width="stretch", type="primary"):
                res = resume_run(selected_id, auto_complete=True)
                st.session_state["monitor_notice"] = res["message"]
                if res["run"]["run_status"] == "PENDING_APPROVAL":
                    navigate_to(
                        "Approval",
                        selected_id,
                        flash=("success", f"Resumed run {selected_id} passed all 5 checks!"),
                    )
                st.rerun()
        with c2:
            if st.button("▶ Resume Next Step Only", width="stretch"):
                resume_run(selected_id, auto_complete=False)
                res = execute_next_step(selected_id)
                st.session_state["monitor_notice"] = res["message"]
                st.rerun()
    elif status == "PENDING_APPROVAL":
        st.info("All 5 checks passed. Explicit student confirmation is required before registration.")
        if st.button("Go to Approval Screen", type="primary"):
            navigate_to("Approval", selected_id)
            st.rerun()
    elif status in ("COMPLETED", "REJECTED"):
        st.success(f"This run reached terminal state **{status}**.")
        b1, b2 = st.columns(2)
        with b1:
            if st.button("Verify Idempotent Resume (Duplicate Protection Check)", width="stretch"):
                res = resume_run(selected_id)
                st.info(res["message"])
        with b2:
            if st.button("➕ Start Another Registration", width="stretch"):
                navigate_to("New Registration")
                st.rerun()
    elif status == "FAILED":
        st.error(
            f"Workflow stopped at **{HUMAN_STEP_NAMES.get(run['current_step'], run['current_step'])}**. "
            "No registration or seat change occurred."
        )
        if st.button("➕ Try Another Registration", type="primary"):
            navigate_to("New Registration")
            st.rerun()

    notice = st.session_state.pop("monitor_notice", None)
    if notice:
        st.toast(notice)

    st.markdown("### Ordered Validation Pipeline (from SQLite `run_steps`)")
    render_step_pipeline(steps)


def render_approval() -> None:
    """Human-in-the-loop Approval screen requiring explicit student confirmation."""
    st.header("Registration Approval Gate")

    pending_runs = list_runs(status_filter="PENDING_APPROVAL")
    selected_id = st.session_state.get("selected_run_id")
    selected_run = get_run(selected_id) if selected_id else None

    if selected_run and selected_run["run_status"] in ("COMPLETED", "REJECTED"):
        st.info(
            f"Run `{selected_run['run_id']}` ({selected_run['student_id']} → {selected_run['course_code']}) "
            f"is **{selected_run['run_status']}**."
        )
        c1, c2, c3 = st.columns(3)
        with c1:
            if st.button("➕ Start Another Registration", type="primary", width="stretch"):
                navigate_to("New Registration")
                st.rerun()
        with c2:
            if st.button("📜 View Registration History", width="stretch"):
                navigate_to("Registration History", selected_run["run_id"])
                st.rerun()
        with c3:
            if pending_runs and st.button(
                f"⏭ Review Next Pending ({len(pending_runs)})",
                width="stretch",
            ):
                navigate_to("Approval", pending_runs[0]["run_id"])
                st.rerun()
        steps = get_run_steps(selected_run["run_id"])
        render_ai_panel(selected_run, steps)
        render_step_pipeline(steps)
        return

    if not pending_runs:
        st.info("There are currently no runs in PENDING_APPROVAL state.")
        if st.button("➕ Start New Registration", type="primary"):
            navigate_to("New Registration")
            st.rerun()
        return

    pending_ids = [r["run_id"] for r in pending_runs]
    _sync_selectbox_key("approval_run_select", pending_ids, selected_id)

    chosen_id = st.selectbox(
        "Select Run Awaiting Confirmation",
        options=pending_ids,
        key="approval_run_select",
        format_func=lambda rid: next(
            (
                f"{r['run_id']} | {r['student_id']} → {r['course_code']} | Updated {r['updated_at']}"
                for r in pending_runs
                if r["run_id"] == rid
            ),
            rid,
        ),
    )
    st.session_state["selected_run_id"] = chosen_id

    summary = get_approval_summary(chosen_id)
    if summary is None:
        st.error("Unable to load approval summary.")
        return

    run = summary["run"]
    student = summary["student"]
    course = summary["course"]
    schedule = summary["schedule"]
    steps = summary["steps"]

    c1, c2 = st.columns(2)
    with c1:
        st.subheader("Student Details")
        if student:
            st.write(f"**ID:** `{student['student_id']}`")
            st.write(f"**Name:** {student['student_name']}")
            st.write(f"**Fee Status:** `{student['fee_status']}`")
    with c2:
        st.subheader("Course Details")
        if course:
            st.write(f"**Code:** `{course['course_code']}`")
            st.write(f"**Course Name:** {course['course_name']}")
            st.write(f"**Prerequisite:** `{course['prerequisite'] or 'None'}`")
            st.write(f"**Available Seats (before confirmation):** `{course['available_seats']}`")
            if schedule:
                sched_str = ", ".join(
                    f"{s['day_of_week']} {s['start_time']}-{s['end_time']}" for s in schedule
                )
                st.write(f"**Schedule:** {sched_str}")

    render_ai_panel(run, steps)

    st.markdown("### All 5 Passed Validations")
    render_step_pipeline(steps)

    st.warning(
        "Seat count will NOT be deducted and registration will NOT be created until you click Confirm Registration."
    )

    b1, b2 = st.columns(2)
    with b1:
        if st.button("✅ Confirm Registration", type="primary", width="stretch"):
            try:
                outcome = confirm_registration(chosen_id)
                level = "success" if outcome["success"] else "error"
                navigate_to("Approval", chosen_id, flash=(level, outcome["message"]))
                st.rerun()
            except ApprovalError as exc:
                st.error(str(exc))
    with b2:
        if st.button("❌ Reject Registration", width="stretch"):
            try:
                outcome = reject_registration(chosen_id)
                navigate_to("Approval", chosen_id, flash=("info", outcome["message"]))
                st.rerun()
            except ApprovalError as exc:
                st.error(str(exc))


def render_history() -> None:
    """Searchable Registration History and SQLite Database Explorer."""
    st.header("Registration History & Database Records")

    tab_runs, tab_regs, tab_db = st.tabs(
        ["Workflow Runs & Step History", "Confirmed Registrations", "Students, Courses & Schedules"]
    )

    with tab_runs:
        f1, f2 = st.columns([2, 1])
        with f1:
            search = st.text_input(
                "Search by Run ID, Student ID, or Course Code",
                placeholder="e.g., S101 or CS301 or RUN-",
            )
        with f2:
            status_filter = st.selectbox(
                "Filter by Status",
                options=[
                    "ALL",
                    "IN_PROGRESS",
                    "PAUSED",
                    "PENDING_APPROVAL",
                    "COMPLETED",
                    "FAILED",
                    "REJECTED",
                ],
            )

        runs = list_runs(status_filter=status_filter, search_query=search)
        if not runs:
            st.info("No matching workflow runs found.")
        else:
            st.dataframe(runs, width="stretch", hide_index=True)

            run_ids = [r["run_id"] for r in runs]
            _sync_selectbox_key("history_run_select", run_ids, st.session_state.get("selected_run_id"))
            inspect_id = st.selectbox(
                "Inspect Step History for Run",
                options=run_ids,
                key="history_run_select",
            )
            inspected_run = get_run(inspect_id)
            inspected_steps = get_run_steps(inspect_id)
            if inspected_run:
                st.markdown(
                    f"**Inspecting `{inspect_id}`** — Status: {render_badge(inspected_run['run_status'])}",
                    unsafe_allow_html=True,
                )
                c_btn1, c_btn2 = st.columns(2)
                with c_btn1:
                    if st.button("Open in Workflow Monitor"):
                        navigate_to("Workflow Monitor", inspect_id)
                        st.rerun()
                with c_btn2:
                    if inspected_run["run_status"] == "PENDING_APPROVAL" and st.button(
                        "Open in Approval Gate"
                    ):
                        navigate_to("Approval", inspect_id)
                        st.rerun()
                render_step_pipeline(inspected_steps)

    with tab_regs:
        regs = get_all_registrations()
        if not regs:
            st.info("No confirmed registrations yet.")
        else:
            st.dataframe(regs, width="stretch", hide_index=True)

    with tab_db:
        students = get_all_students()
        st.subheader(f"Students (`students` — {len(students)} records)")
        st.dataframe(students, width="stretch", hide_index=True)

        courses = get_all_courses()
        st.subheader(f"Courses (`courses` — {len(courses)} records)")
        st.dataframe(courses, width="stretch", hide_index=True)

        schedules = get_all_schedules()
        st.subheader(f"Schedules (`course_schedule` — {len(schedules)} slots)")
        st.dataframe(schedules, width="stretch", hide_index=True)


def render_sidebar() -> str:
    """Sidebar navigation, AI mode indicator, and safe database reset."""
    with st.sidebar:
        st.title("Enrollix")
        st.caption("Course Registration Agent")

        if "pending_page" in st.session_state:
            st.session_state["active_page"] = st.session_state.pop("pending_page")
        if "active_page" not in st.session_state or st.session_state["active_page"] not in PAGES:
            st.session_state["active_page"] = PAGES[0]

        st.radio(
            "Navigation",
            options=list(PAGES),
            key="active_page",
        )

        st.divider()
        ai_cfg = get_ai_config()
        st.caption("AI Explanation Layer")
        if ai_cfg["is_live_ready"]:
            st.success(ai_cfg["mode_label"])
        else:
            st.warning(ai_cfg["mode_label"])

        st.caption(f"Database: `{resolve_db_path().name}`")

        with st.expander("Demo Reset"):
            confirm_reset = st.checkbox("Confirm reset to seed data")
            if st.button("Reset Database", disabled=not confirm_reset, width="stretch"):
                reset_db()
                for key in (
                    "selected_run_id",
                    "monitor_run_select",
                    "approval_run_select",
                    "history_run_select",
                ):
                    st.session_state.pop(key, None)
                st.success("Database reset to clean sample fixtures.")
                st.rerun()

    return st.session_state.get("active_page", PAGES[0])


def main() -> None:
    """Entry point for the Enrollix Streamlit application."""
    st.set_page_config(
        page_title="Enrollix — Course Registration Workflow",
        page_icon="🎓",
        layout="wide",
    )
    init_db()
    inject_styles()

    active_page = render_sidebar()
    render_top_nav(active_page)
    show_flash_banner()

    if active_page == "Dashboard":
        render_dashboard()
    elif active_page == "New Registration":
        render_new_registration()
    elif active_page == "Workflow Monitor":
        render_workflow_monitor()
    elif active_page == "Approval":
        render_approval()
    else:
        render_history()


if __name__ == "__main__":
    main()
