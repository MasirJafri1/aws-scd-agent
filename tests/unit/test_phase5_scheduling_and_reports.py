"""Phase 5 unit tests: OR-Tools CP-SAT scheduler, risk cards, and report exports."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from starterkit.schemas.common import Metric, RiskSeverity, TaskContract, TimeInterval
from starterkit.services.reports import build_risk_card, export_report_csv, export_report_markdown
from starterkit.services.scheduling import ScheduleInputError, schedule_tasks


def test_feasible_schedule_respects_fixed_breaks_windows_deps_deadlines() -> None:
    day = datetime(2026, 12, 12, 9, 0, tzinfo=UTC)
    horizon_end = day + timedelta(hours=8)  # 09:00 - 17:00

    fixed_med = TaskContract(
        id="med-1",
        domain="healthcare",
        workspace="ws-1",
        title="Morning Dose (Fixed)",
        duration_minutes=15,
        fixed_start=day + timedelta(minutes=30),  # 09:30 - 09:45
        fixed_end=day + timedelta(minutes=45),
        priority=1,
    )
    t1 = TaskContract(
        id="t1",
        domain="healthcare",
        workspace="ws-1",
        title="Prep Lab Folder",
        duration_minutes=60,
        priority=2,
        deadline=day + timedelta(hours=4),
    )
    t2 = TaskContract(
        id="t2",
        domain="healthcare",
        workspace="ws-1",
        title="Review Lab Results",
        duration_minutes=45,
        dependencies=["t1"],
        priority=2,
    )
    lunch = TimeInterval(start=day + timedelta(hours=3), end=day + timedelta(hours=4))
    work_win = TimeInterval(start=day, end=horizon_end)

    res = schedule_tasks(
        tasks=[fixed_med, t1, t2],
        horizon_start=day,
        horizon_end=horizon_end,
        working_windows=[work_win],
        breaks=[lunch],
    )
    assert res.status in {"optimal", "feasible"}
    assert len(res.scheduled) == 3
    assert res.unscheduled == []

    by_id = {b.task_id: b for b in res.scheduled}
    assert by_id["med-1"].start == fixed_med.fixed_start
    assert by_id["med-1"].end == fixed_med.fixed_end
    assert by_id["t1"].end <= by_id["t2"].start
    assert by_id["t1"].end <= t1.deadline  # type: ignore[operator]


def test_overloaded_day_reports_unscheduled_tasks() -> None:
    day = datetime(2026, 12, 12, 9, 0, tzinfo=UTC)
    horizon_end = day + timedelta(hours=2)  # only 120 mins

    t_high = TaskContract(
        id="high",
        domain="productivity",
        workspace="ws-1",
        title="Urgent",
        duration_minutes=90,
        priority=1,
    )
    t_low = TaskContract(
        id="low",
        domain="productivity",
        workspace="ws-1",
        title="Backlog",
        duration_minutes=60,
        priority=5,
    )

    res = schedule_tasks([t_high, t_low], day, horizon_end)
    assert res.status in {"optimal", "feasible"}
    assert [b.task_id for b in res.scheduled] == ["high"]
    assert len(res.unscheduled) == 1
    assert res.unscheduled[0].task_id == "low"


def test_urgent_event_replans_flexible_work_only() -> None:
    day = datetime(2026, 12, 12, 9, 0, tzinfo=UTC)
    horizon_end = day + timedelta(hours=5)

    fixed_standup = TaskContract(
        id="standup",
        domain="productivity",
        workspace="ws-1",
        title="Standup",
        duration_minutes=30,
        fixed_start=day,
        fixed_end=day + timedelta(minutes=30),
        priority=1,
    )
    flex_a = TaskContract(
        id="a",
        domain="productivity",
        workspace="ws-1",
        title="Task A",
        duration_minutes=60,
        priority=2,
    )

    res1 = schedule_tasks([fixed_standup, flex_a], day, horizon_end)
    prev = {b.task_id: b.start for b in res1.scheduled if not b.is_fixed}

    # Add urgent 2-hour meeting overlapping where Task A was placed (09:30 - 11:30)
    urgent = TaskContract(
        id="urgent",
        domain="productivity",
        workspace="ws-1",
        title="Urgent Meeting",
        duration_minutes=120,
        fixed_start=day + timedelta(minutes=30),
        fixed_end=day + timedelta(minutes=150),
        priority=1,
    )
    res2 = schedule_tasks([fixed_standup, urgent, flex_a], day, horizon_end, previous_starts=prev)
    by_id = {b.task_id: b for b in res2.scheduled}
    assert by_id["standup"].start == fixed_standup.fixed_start
    assert by_id["urgent"].start == urgent.fixed_start
    assert by_id["a"].start >= urgent.fixed_end  # type: ignore[operator]


def test_scheduler_invalid_inputs_and_fixed_conflict() -> None:
    day = datetime(2026, 12, 12, 9, 0, tzinfo=UTC)
    with pytest.raises(ScheduleInputError, match="horizon_end"):
        schedule_tasks([], day, day)

    with pytest.raises(ScheduleInputError, match="max_solve_seconds"):
        schedule_tasks([], day, day + timedelta(hours=1), max_solve_seconds=0)

    c1 = TaskContract(
        id="c1",
        domain="productivity",
        workspace="ws-1",
        title="C1",
        duration_minutes=30,
        dependencies=["c2"],
    )
    c2 = TaskContract(
        id="c2",
        domain="productivity",
        workspace="ws-1",
        title="C2",
        duration_minutes=30,
        dependencies=["c1"],
    )
    with pytest.raises(ScheduleInputError, match="Dependency cycle"):
        schedule_tasks([c1, c2], day, day + timedelta(hours=2))

    # Overlapping fixed events -> infeasible
    f1 = TaskContract(
        id="f1",
        domain="productivity",
        workspace="ws-1",
        title="F1",
        duration_minutes=60,
        fixed_start=day,
        fixed_end=day + timedelta(hours=1),
    )
    f2 = TaskContract(
        id="f2",
        domain="productivity",
        workspace="ws-1",
        title="F2",
        duration_minutes=60,
        fixed_start=day + timedelta(minutes=30),
        fixed_end=day + timedelta(minutes=90),
    )
    res = schedule_tasks([f1, f2], day, day + timedelta(hours=4))
    assert res.status == "infeasible"
    assert res.solver_status == "FIXED_EVENT_CONFLICT"


def test_risk_card_and_report_exports() -> None:
    risk = build_risk_card(
        domain="finance",
        workspace="ws-1",
        title="Cash shortage projected",
        severity=RiskSeverity.HIGH,
        evidence="Balance drops below ₹0 on Day 12",
        recommendation="Follow up on overdue invoice INV-102",
    )
    md = export_report_markdown(
        title="Vyapar360 Cash Summary",
        metrics=[Metric(label="Available Cash", value="₹18,200")],
        risks=[risk],
        sections=[("Notes", "Synthetic dataset")],
    )
    assert "# Vyapar360 Cash Summary" in md
    assert "[HIGH] Cash shortage projected" in md

    csv_bytes = export_report_csv([{"invoice": "INV-102", "amount": 12000}])
    assert b"invoice,amount" in csv_bytes
    assert b"INV-102,12000" in csv_bytes
