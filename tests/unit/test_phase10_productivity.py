"""Phase 10 unit tests: LifeOps productivity rules, replanning, and calendar approval."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

from starterkit.config import AppConfig
from starterkit.core.approvals import ApprovalService
from starterkit.core.plugins import ServiceContext
from starterkit.db.repository import Repository
from starterkit.domains.productivity.rules import (
    analyze_productivity_risks,
    detect_schedule_conflicts_core,
    extract_tasks_from_text_core,
    reschedule_unfinished_tasks_core,
    seed_productivity_demo,
)
from starterkit.domains.productivity.tools import build_productivity_tools
from starterkit.schemas.common import TaskContract


def test_task_extraction_does_not_invent_dates() -> None:
    extracted = extract_tasks_from_text_core(
        "- Finish API spec 60m P1\n* Review PR #142 (30 mins, P2)\n"
    )
    assert len(extracted) == 2
    assert extracted[0]["duration_minutes"] == 60
    assert extracted[0]["priority"] == 1
    assert extracted[0]["deadline_iso"] is None
    assert extracted[0]["requires_confirmation"] is True


def test_replan_preserves_fixed_and_completed_tasks() -> None:
    day = datetime(2026, 12, 12, 9, 0, tzinfo=UTC)
    standup = TaskContract(
        id="standup",
        domain="productivity",
        workspace="ws-1",
        title="Standup",
        duration_minutes=30,
        fixed_start=day,
        fixed_end=day + timedelta(minutes=30),
        priority=1,
    )
    done_task = TaskContract(
        id="done",
        domain="productivity",
        workspace="ws-1",
        title="Already Completed",
        duration_minutes=30,
        completed=True,
    )
    flex = TaskContract(
        id="flex",
        domain="productivity",
        workspace="ws-1",
        title="Deep Work",
        duration_minutes=60,
        priority=2,
    )
    urgent = TaskContract(
        id="urgent",
        domain="productivity",
        workspace="ws-1",
        title="Urgent 2h Meeting",
        duration_minutes=120,
        fixed_start=day + timedelta(minutes=30),
        fixed_end=day + timedelta(minutes=150),
        priority=1,
    )

    diff = reschedule_unfinished_tasks_core(
        [standup, done_task, flex], urgent, day, day + timedelta(hours=6)
    )
    assert diff["skipped_completed"] == ["done"]
    by_id = {b["task_id"]: b for b in diff["scheduled_after"]}
    assert by_id["standup"]["start"] == standup.fixed_start.isoformat()  # type: ignore[union-attr]
    assert by_id["urgent"]["start"] == urgent.fixed_start.isoformat()  # type: ignore[union-attr]
    assert len(diff["moved_tasks"]) == 1


def test_overlapping_fixed_events_detected() -> None:
    day = datetime(2026, 12, 12, 9, 0, tzinfo=UTC)
    a = TaskContract(
        id="a",
        domain="productivity",
        workspace="ws-1",
        title="M1",
        duration_minutes=60,
        fixed_start=day,
        fixed_end=day + timedelta(hours=1),
    )
    b = TaskContract(
        id="b",
        domain="productivity",
        workspace="ws-1",
        title="M2",
        duration_minutes=60,
        fixed_start=day + timedelta(minutes=30),
        fixed_end=day + timedelta(minutes=90),
    )
    conflicts = detect_schedule_conflicts_core([a, b])
    assert len(conflicts) == 1
    assert conflicts[0]["type"] == "fixed_overlap"


def test_productivity_demo_and_calendar_approval(tmp_path: Path) -> None:
    db_url = f"sqlite:///{(tmp_path / 'prod.db').as_posix()}"
    repo = Repository(db_url)
    cfg = AppConfig(app_domain="productivity", agent_mode="offline", database_url=db_url)
    ctx = ServiceContext(config=cfg, domain="productivity", workspace="ws-1", session_id="s1")
    ctx.repo = repo
    approvals = ApprovalService(repo)
    ctx.approval_service = approvals

    seed = seed_productivity_demo(ctx)
    assert seed["tasks"] == 10
    assert seed["fixed_meetings"] == 2
    assert isinstance(analyze_productivity_risks(ctx), list)

    tools = {
        getattr(t, "tool_name", getattr(t, "__name__", "")): t
        for t in build_productivity_tools(ctx)
    }
    cal = tools["propose_calendar_event"]._tool_func(
        "Focus Block", "2026-12-12T10:00:00Z", "2026-12-12T11:00:00Z"
    )
    assert cal["status"] == "pending"

    done, res = approvals.approve_and_execute(cal["action_id"], "productivity", "ws-1")
    assert done.status == "succeeded"
    assert res["title"] == "Focus Block"
    assert len(repo.list_domain_records("productivity", "ws-1", "calendar_event")) == 1
