"""Shared 6-page Streamlit browser UI for all domain plugins."""

from __future__ import annotations

import json
from datetime import timedelta
from typing import Any

import pandas as pd
import plotly.express as px
import streamlit as st

from starterkit.core.approvals import ActionError, ApprovalService
from starterkit.core.plugins import DomainPlugin, PluginRegistry, ServiceContext
from starterkit.core.runtime import AgentRuntime
from starterkit.db.models import TaskRecord
from starterkit.db.repository import Repository, safe_json_dumps
from starterkit.schemas.common import ActionStatus, Metric, TaskContract, to_local_tz, utc_now
from starterkit.services.extraction import (
    ExtractionResult,
    commit_confirmed_records,
    extract_document,
)
from starterkit.services.ingestion import IngestionError, ingest_file
from starterkit.services.reports import export_report_markdown
from starterkit.services.scheduling import ScheduleInputError, schedule_tasks
from starterkit.ui.theme import render_brand_mark, render_page_header
from starterkit.ui.widgets import render_metrics_row, render_risk_cards


def render_sidebar(
    plugin: DomainPlugin,
    ctx: ServiceContext,
    registry: PluginRegistry,
) -> None:
    """Render LifeOps sidebar with workspace, runtime mode, and sample day loader."""
    _ = registry
    with st.sidebar:
        render_brand_mark()
        st.caption(plugin.tagline)
        st.divider()

        ws_input = st.text_input(
            "Workspace",
            value=ctx.workspace,
            key="sidebar_workspace_input",
        ).strip()
        if ws_input and ws_input != st.session_state.get("ui_workspace"):
            st.session_state["ui_workspace"] = ws_input
            st.session_state.pop("pending_extraction", None)
            st.session_state.pop("last_schedule_result", None)
            st.rerun()

        mode_idx = 0 if ctx.config.agent_mode == "live" else 1
        live_label = (
            "LIVE (Amazon Bedrock)"
            if ctx.config.llm_provider == "bedrock"
            else f"LIVE (Groq: {ctx.config.groq_model_id})"
        )
        selected_mode = st.radio(
            "Assistant Mode",
            options=["live", "offline"],
            index=mode_idx,
            format_func=lambda m: live_label if m == "live" else "OFFLINE (Demo Mode)",
            key="sidebar_mode_radio",
        )
        if selected_mode != st.session_state.get("ui_agent_mode"):
            st.session_state["ui_agent_mode"] = selected_mode
            st.rerun()

        if ctx.config.agent_mode == "live":
            if ctx.config.llm_provider == "bedrock":
                st.success(
                    f"LIVE (Bedrock): `{ctx.config.bedrock_model_id}` ({ctx.config.aws_region})"
                )
            else:
                st.success(f"LIVE (Groq): `{ctx.config.groq_model_id}`")
        else:
            st.warning("OFFLINE DEMO MODE — deterministic local adapter active")

        st.divider()
        st.subheader("Sample Day Setup")
        confirm_reset = st.checkbox(
            "Confirm workspace reset before loading sample day",
            key="confirm_demo_reset",
        )
        if st.button("Load Sample Day", disabled=not confirm_reset, use_container_width=True):
            assert ctx.repo is not None
            ctx.repo.reset_workspace(ctx.domain, ctx.workspace)
            summary = plugin.demo_loader(ctx)
            st.session_state.pop("pending_extraction", None)
            st.session_state.pop("last_schedule_result", None)
            st.success(f"Loaded LifeOps sample day: {summary}")
            st.rerun()


def render_overview_page(plugin: DomainPlugin, ctx: ServiceContext) -> None:
    assert ctx.repo is not None
    repo: Repository = ctx.repo

    render_page_header(
        eyebrow="Command Center",
        title="Daily Overview",
        subtitle=(
            "Track active commitments, priority workload, and simulate urgent schedule changes."
        ),
    )

    # Let the domain plugin render its custom KPIs, charts, and panels
    plugin.dashboard_renderer(ctx)

    docs = repo.list_documents(ctx.domain, ctx.workspace)
    records = repo.list_domain_records(ctx.domain, ctx.workspace, verified_only=True)
    tasks = repo.list_tasks(ctx.domain, ctx.workspace)
    actions = repo.list_actions(ctx.domain, ctx.workspace)
    risks = plugin.risk_analyzer(ctx)

    if not records and not tasks and not docs:
        render_metrics_row(
            [
                Metric(label="Documents", value="0"),
                Metric(label="Verified Records", value="0"),
                Metric(label="Tasks", value="0"),
                Metric(label="Pending Actions", value="0"),
            ]
        )

    st.subheader("Active Risks")
    render_risk_cards(risks)

    md_report = export_report_markdown(
        title=f"{plugin.name} ({ctx.workspace}) Summary Report",
        metrics=[
            Metric(label="Documents", value=str(len(docs))),
            Metric(label="Verified Records", value=str(len(records))),
            Metric(label="Tasks", value=str(len(tasks))),
            Metric(
                label="Pending Actions",
                value=str(sum(1 for a in actions if a.status == ActionStatus.PENDING.value)),
            ),
        ],
        risks=risks,
    )
    st.download_button(
        label="Download Summary Report (Markdown)",
        data=md_report,
        file_name=f"{ctx.domain}_{ctx.workspace}_report.md",
        mime="text/markdown",
    )


def render_agent_page(plugin: DomainPlugin, ctx: ServiceContext) -> None:
    assert ctx.repo is not None
    repo: Repository = ctx.repo

    render_page_header(
        eyebrow="AI Copilot",
        title="Productivity Assistant",
        subtitle=(
            "Extract tasks, optimize schedules with OR-Tools, and inspect real Strands tool traces."
        ),
    )
    if ctx.config.agent_mode == "offline":
        st.info("Running in **OFFLINE DEMO MODE**. Switch to LIVE in the sidebar for Bedrock.")

    if plugin.suggested_prompts:
        st.caption("Suggested prompts:")
        cols = st.columns(len(plugin.suggested_prompts))
        for idx, sp in enumerate(plugin.suggested_prompts):
            with cols[idx]:
                if st.button(sp, key=f"suggested_{ctx.domain}_{idx}", use_container_width=True):
                    st.session_state["queued_prompt"] = sp

    messages = repo.list_chat_messages(ctx.domain, ctx.workspace, ctx.session_id, limit=50)
    for msg in messages:
        with st.chat_message(msg.role):
            st.markdown(msg.content)

    queued = st.session_state.pop("queued_prompt", None)
    user_input = st.chat_input(f"Ask {plugin.name}...")
    prompt_to_run = queued or user_input

    if prompt_to_run:
        with st.chat_message("user"):
            st.markdown(prompt_to_run)
        with st.spinner(f"Running {plugin.name} ({ctx.config.agent_mode})..."):
            result = AgentRuntime(plugin, ctx).run_turn(prompt_to_run)
        with st.chat_message("assistant"):
            if result.error:
                st.error(result.reply)
            else:
                st.markdown(result.reply)
            if result.traces:
                label = f"Tool Trace ({len(result.traces)} calls, {result.latency_ms} ms)"
                with st.expander(label):
                    for tr in result.traces:
                        st.write(
                            f"- `{tr.tool_name}` — **{tr.status.value}** "
                            f"({tr.duration_ms} ms): {tr.safe_summary}"
                        )
        st.rerun()

    recent_events = repo.list_tool_events(
        ctx.domain, ctx.workspace, session_id=ctx.session_id, limit=15
    )
    if recent_events:
        with st.expander("Recent Session Tool Events"):
            df_ev = pd.DataFrame(
                [
                    {
                        "tool": e.tool_name,
                        "status": e.status,
                        "duration_ms": e.duration_ms,
                        "summary": e.safe_summary,
                    }
                    for e in recent_events
                ]
            )
            st.dataframe(df_ev, use_container_width=True, hide_index=True)


def render_documents_page(plugin: DomainPlugin, ctx: ServiceContext) -> None:
    assert ctx.repo is not None and ctx.storage is not None
    repo: Repository = ctx.repo

    render_page_header(
        eyebrow="Ingestion Pipeline",
        title="Notes & Document Imports",
        subtitle=(
            "Upload CSV, Excel, JSON, PDF, or text notes with SHA-256 deduplication and preview."
        ),
    )
    schema_names = list(plugin.ingestion_schemas.keys())

    uploaded = st.file_uploader(
        "Upload CSV, JSON, XLSX, PDF, PNG/JPG, or TXT (max 10 MB)",
        type=["csv", "json", "xlsx", "pdf", "png", "jpg", "jpeg", "txt"],
        key=f"uploader_{ctx.domain}_{ctx.workspace}",
    )
    selected_schema_key = (
        st.selectbox("Target Record Schema", options=schema_names) if schema_names else None
    )

    if uploaded is not None and st.button("Ingest & Extract Preview", type="primary"):
        try:
            outcome = ingest_file(
                repo=repo,
                storage=ctx.storage,
                domain=ctx.domain,
                workspace=ctx.workspace,
                filename=uploaded.name,
                content=uploaded.getvalue(),
            )
            if outcome.is_duplicate:
                st.info(
                    f"Duplicate file detected by SHA-256; reusing `{outcome.document.filename}`."
                )
            if selected_schema_key:
                schema_cls = plugin.ingestion_schemas[selected_schema_key]
                extraction = extract_document(
                    outcome.document, schema_cls, ctx, parsed=outcome.parsed
                )
                st.session_state["pending_extraction"] = {
                    "doc_id": outcome.document.id,
                    "filename": outcome.document.filename,
                    "record_type": selected_schema_key,
                    "result": extraction,
                }
        except IngestionError as exc:
            st.error(f"Ingestion failed: {exc}")

    pending: dict[str, Any] | None = st.session_state.get("pending_extraction")
    if pending is not None:
        ext: ExtractionResult = pending["result"]
        st.subheader(f"Extraction Preview — {pending['filename']}")
        for warn in ext.warnings:
            st.warning(warn)
        if ext.error:
            st.error(f"Extraction error: {ext.error}")

        if ext.records:
            df_preview = pd.DataFrame(ext.records)
            edited_df = st.data_editor(df_preview, num_rows="dynamic", use_container_width=True)
            if st.button("Confirm & Save Verified Records"):
                doc_rec = repo.get_document(pending["doc_id"], ctx.domain, ctx.workspace)
                if doc_rec:
                    confirmed_rows = edited_df.where(pd.notnull(edited_df), None).to_dict(
                        orient="records"
                    )
                    saved_ids = commit_confirmed_records(
                        repo, doc_rec, pending["record_type"], confirmed_rows
                    )
                    st.session_state.pop("pending_extraction", None)
                    st.success(f"Saved {len(saved_ids)} verified records.")
                    st.rerun()
        elif ext.unverified_fields:
            st.info("Unverified items require manual completion before saving:")
            st.json(ext.unverified_fields)

    st.subheader("Uploaded Documents")
    docs = repo.list_documents(ctx.domain, ctx.workspace)
    if not docs:
        st.info("No documents uploaded in this workspace yet.")
    else:
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "filename": d.filename,
                        "mime_type": d.mime_type,
                        "size_bytes": d.size_bytes,
                        "status": d.status,
                        "sha256": d.sha256[:12] + "...",
                    }
                    for d in docs
                ]
            ),
            use_container_width=True,
            hide_index=True,
        )


def render_planner_page(plugin: DomainPlugin, ctx: ServiceContext) -> None:
    assert ctx.repo is not None
    repo: Repository = ctx.repo

    render_page_header(
        eyebrow="OR-Tools CP-SAT",
        title="Constraint Daily Planner",
        subtitle="Pack flexible tasks around immutable fixed meetings with zero overlaps.",
    )
    with st.expander("Add Task or Fixed Commitment"):
        with st.form("add_task_form", clear_on_submit=True):
            title = st.text_input("Title")
            duration = st.number_input("Duration (minutes)", min_value=5, max_value=480, value=45)
            priority = st.slider("Priority (1 = highest, 5 = lowest)", 1, 5, 3)
            is_fixed = st.checkbox("Fixed time commitment")
            start_hour = st.number_input("Fixed start hour (0-23, if fixed)", 0, 23, 10)
            submitted = st.form_submit_button("Add Task")
            if submitted and title.strip():
                now_local = to_local_tz(utc_now(), ctx.config.timezone).replace(
                    hour=int(start_hour), minute=0, second=0, microsecond=0
                )
                fixed_s = now_local if is_fixed else None
                fixed_e = (
                    (now_local + timedelta(minutes=int(duration))) if is_fixed else None
                )
                repo.add_task(
                    TaskRecord(
                        domain=ctx.domain,
                        workspace=ctx.workspace,
                        title=title.strip(),
                        duration_minutes=int(duration),
                        fixed_start=fixed_s,
                        fixed_end=fixed_e,
                        priority=int(priority),
                        source_ids_json=safe_json_dumps(["manual_ui"]),
                    )
                )
                st.success(f"Added task '{title.strip()}'.")
                st.rerun()

    tasks = repo.list_tasks(ctx.domain, ctx.workspace)
    if not tasks:
        st.info("No tasks in this workspace. Add a task or load demo data.")
        return

    st.dataframe(
        pd.DataFrame(
            [
                {
                    "title": t.title,
                    "duration_min": t.duration_minutes,
                    "priority": t.priority,
                    "fixed": t.fixed_start is not None,
                    "completed": t.completed,
                }
                for t in tasks
            ]
        ),
        use_container_width=True,
        hide_index=True,
    )

    if st.button("Optimize Schedule (OR-Tools CP-SAT)", type="primary"):
        day_start = utc_now().replace(minute=0, second=0, microsecond=0)
        day_end = day_start + timedelta(hours=12)
        contracts = [
            TaskContract(
                id=t.id,
                domain=t.domain,
                workspace=t.workspace,
                title=t.title,
                duration_minutes=t.duration_minutes,
                deadline=t.deadline,
                fixed_start=t.fixed_start,
                fixed_end=t.fixed_end,
                dependencies=json.loads(t.dependencies_json),
                priority=t.priority,
                optional=t.optional,
                completed=t.completed,
            )
            for t in tasks
        ]
        try:
            res = schedule_tasks(contracts, day_start, day_end)
            st.session_state["last_schedule_result"] = res
        except ScheduleInputError as exc:
            st.error(f"Invalid schedule input: {exc}")

    sched = st.session_state.get("last_schedule_result")
    if sched is not None:
        st.subheader(f"Schedule Result (`{sched.status}` — {sched.solve_time_ms} ms)")
        if sched.scheduled:
            df_s = pd.DataFrame(
                [
                    {
                        "Task": b.title,
                        "Start": to_local_tz(b.start, ctx.config.timezone).strftime("%H:%M"),
                        "End": to_local_tz(b.end, ctx.config.timezone).strftime("%H:%M"),
                        "Start_dt": to_local_tz(b.start, ctx.config.timezone),
                        "End_dt": to_local_tz(b.end, ctx.config.timezone),
                        "Type": "Fixed" if b.is_fixed else "Flexible",
                    }
                    for b in sched.scheduled
                ]
            )
            fig = px.timeline(
                df_s,
                x_start="Start_dt",
                x_end="End_dt",
                y="Task",
                color="Type",
                color_discrete_map={"Fixed": "#0F172A", "Flexible": "#4F46E5"},
                title="Optimized Daily Timeline",
            )
            fig.update_yaxes(autorange="reversed")
            fig.update_layout(
                template="plotly_white",
                font=dict(family="Inter, sans-serif", color="#0F172A", size=12),
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                margin=dict(l=16, r=16, t=42, b=16),
                height=380,
            )
            st.plotly_chart(fig, use_container_width=True)
            st.dataframe(
                df_s[["Task", "Start", "End", "Type"]],
                use_container_width=True,
                hide_index=True,
            )
        if sched.unscheduled:
            st.warning("Unscheduled Tasks:")
            for u in sched.unscheduled:
                st.write(f"- **{u.title}**: {u.reason}")


def render_actions_page(plugin: DomainPlugin, ctx: ServiceContext) -> None:
    assert ctx.repo is not None and ctx.approval_service is not None
    repo: Repository = ctx.repo
    approvals: ApprovalService = ctx.approval_service

    render_page_header(
        eyebrow="Human-in-the-Loop",
        title="Pending Approvals",
        subtitle="Review and idempotently execute proposed calendar events and email drafts.",
    )
    actions = repo.list_actions(ctx.domain, ctx.workspace)
    if not actions:
        st.info("No proposed actions in this workspace yet.")
        return

    for act in actions:
        with st.container(border=True):
            st.markdown(f"**{act.title}** (`{act.action_type}`) — Status: `{act.status}`")
            st.json(json.loads(act.payload_json))
            if act.error_message:
                st.error(act.error_message)
            if act.status == ActionStatus.PENDING.value:
                c1, c2 = st.columns(2)
                with c1:
                    if st.button("Approve & Execute", key=f"approve_{act.id}", type="primary"):
                        try:
                            _, res = approvals.approve_and_execute(
                                act.id, ctx.domain, ctx.workspace
                            )
                            st.success(f"Executed: {res}")
                            st.rerun()
                        except ActionError as exc:
                            st.error(str(exc))
                with c2:
                    if st.button("Reject", key=f"reject_{act.id}"):
                        try:
                            approvals.reject_action(act.id, ctx.domain, ctx.workspace)
                            st.warning("Action rejected.")
                            st.rerun()
                        except ActionError as exc:
                            st.error(str(exc))


def render_activity_page(plugin: DomainPlugin, ctx: ServiceContext) -> None:
    assert ctx.repo is not None
    repo: Repository = ctx.repo

    render_page_header(
        eyebrow="Observability",
        title="Audit & Activity Log",
        subtitle="Complete execution trace of agent tools, approvals, and ingested documents.",
    )
    events = repo.list_tool_events(ctx.domain, ctx.workspace, limit=50)
    actions = repo.list_actions(ctx.domain, ctx.workspace)
    docs = repo.list_documents(ctx.domain, ctx.workspace)

    st.subheader("Tool Execution History")
    if events:
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "time": to_local_tz(e.created_at, ctx.config.timezone).strftime(
                            "%Y-%m-%d %H:%M:%S"
                        ),
                        "tool": e.tool_name,
                        "status": e.status,
                        "duration_ms": e.duration_ms,
                        "summary": e.safe_summary,
                    }
                    for e in events
                ]
            ),
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.info("No tool events recorded yet.")

    st.subheader("Action Audit Log")
    if actions:
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "title": a.title,
                        "type": a.action_type,
                        "status": a.status,
                        "idempotency_key": a.idempotency_key,
                    }
                    for a in actions
                ]
            ),
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.info("No actions recorded yet.")

    st.subheader(f"Documents ({len(docs)})")
    if docs:
        st.dataframe(
            pd.DataFrame([{"filename": d.filename, "status": d.status} for d in docs]),
            use_container_width=True,
            hide_index=True,
        )


def make_page_runner(
    render_fn: Any, plugin: DomainPlugin, ctx: ServiceContext
) -> Any:
    def _run() -> None:
        render_fn(plugin, ctx)

    return _run
