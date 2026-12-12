"""LifeOps dashboard renderer."""

from __future__ import annotations

import json
from collections import Counter
from datetime import timedelta

import pandas as pd
import streamlit as st

from starterkit.core.plugins import ServiceContext
from starterkit.domains.productivity.rules import (
    detect_schedule_conflicts_core,
    reschedule_unfinished_tasks_core,
)
from starterkit.schemas.common import ChartSpec, Metric, TaskContract, utc_now
from starterkit.ui.widgets import render_chart_spec, render_metrics_row


def render_productivity_dashboard(ctx: ServiceContext) -> None:
    assert ctx.repo is not None
    tasks = ctx.repo.list_tasks(ctx.domain, ctx.workspace)
    if not tasks:
        st.info(
            "No tasks yet. Use **Load Sample Day** in the sidebar "
            "or add commitments in **Daily Planner**."
        )
        return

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
    pending = [t for t in contracts if not t.completed]
    fixed = [t for t in pending if t.fixed_start is not None]
    completed = [t for t in contracts if t.completed]
    conflicts = detect_schedule_conflicts_core(contracts)
    total_mins = sum(t.duration_minutes for t in pending)

    render_metrics_row(
        [
            Metric(label="Active Tasks", value=str(len(pending))),
            Metric(label="Fixed Meetings", value=str(len(fixed))),
            Metric(label="Total Workload", value=f"{round(total_mins / 60, 1)} hrs"),
            Metric(
                label="Completed / Conflicts",
                value=f"{len(completed)} / {len(conflicts)}",
                delta="Conflict!" if conflicts else "Clear",
            ),
        ]
    )

    if conflicts:
        st.error(f"Schedule Conflicts Detected: {conflicts}")

    # Visual workload breakdown by priority
    prio_counts = Counter(f"P{t.priority}" for t in pending)
    prio_data = [
        {"Priority": p, "Tasks": prio_counts.get(p, 0)}
        for p in ("P1", "P2", "P3", "P4", "P5")
        if prio_counts.get(p, 0) > 0
    ]
    c_chart, c_list = st.columns([1.2, 1.8])
    with c_chart:
        render_chart_spec(
            ChartSpec(
                title="Active Tasks by Priority",
                chart_type="bar",
                data=prio_data,
                x="Priority",
                y="Tasks",
                y_label="Task Count",
            )
        )
    with c_list:
        st.subheader("Active Backlog")
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Task": t.title,
                        "Duration (m)": t.duration_minutes,
                        "Priority": f"P{t.priority}",
                        "Type": "Fixed Meeting" if t.fixed_start is not None else "Flexible",
                    }
                    for t in pending
                ]
            ),
            use_container_width=True,
            hide_index=True,
        )

    st.subheader("Urgent Meeting Replan Simulator")
    urgent_mins = st.slider(
        "Insert an urgent meeting (minutes)", 30, 180, 120, step=30, key="lifeops_urg_mins"
    )
    day = utc_now().replace(hour=4, minute=0, second=0, microsecond=0)
    urgent = TaskContract(
        id="sim-urgent",
        domain=ctx.domain,
        workspace=ctx.workspace,
        title="Urgent Meeting (Simulated)",
        duration_minutes=int(urgent_mins),
        fixed_start=day + timedelta(minutes=60),
        fixed_end=day + timedelta(minutes=60 + int(urgent_mins)),
        priority=1,
    )
    diff = reschedule_unfinished_tasks_core(contracts, urgent, day, day + timedelta(hours=10))
    c1, c2 = st.columns(2)
    with c1:
        st.write(f"**Moved Flexible Tasks ({len(diff['moved_tasks'])})**")
        if diff["moved_tasks"]:
            st.dataframe(
                pd.DataFrame(diff["moved_tasks"]), use_container_width=True, hide_index=True
            )
        else:
            st.info("No flexible tasks needed to move.")
    with c2:
        st.write(f"**Deferred / Unscheduled ({len(diff['deferred_tasks'])})**")
        if diff["deferred_tasks"]:
            st.dataframe(
                pd.DataFrame(diff["deferred_tasks"]), use_container_width=True, hide_index=True
            )
        else:
            st.success("All active tasks fit within the day.")
