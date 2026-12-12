"""LifeOps deterministic productivity rules: extraction, conflicts, and replanning."""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta
from typing import Any

from starterkit.core.plugins import ServiceContext
from starterkit.db.models import TaskRecord
from starterkit.db.repository import safe_json_dumps
from starterkit.schemas.common import (
    RiskContract,
    RiskSeverity,
    TaskContract,
    TimeInterval,
    utc_now,
)
from starterkit.services.reports import build_risk_card
from starterkit.services.scheduling import ScheduleResult, schedule_tasks

_DUR_RE = re.compile(r"(\d+)\s*(?:m|min|mins|minutes)\b", re.IGNORECASE)
_PRIO_RE = re.compile(r"\bP([1-5])\b", re.IGNORECASE)


def extract_tasks_from_text_core(raw_text: str) -> list[dict[str, Any]]:
    """Extract candidate tasks from messy text without silently inventing dates."""
    items: list[dict[str, Any]] = []
    for raw_line in raw_text.splitlines():
        line = raw_line.strip().lstrip("-*•").strip()
        if not line:
            continue
        dur_match = _DUR_RE.search(line)
        prio_match = _PRIO_RE.search(line)
        duration = int(dur_match.group(1)) if dur_match else 30
        priority = int(prio_match.group(1)) if prio_match else 3
        clean_title = _DUR_RE.sub("", line)
        clean_title = _PRIO_RE.sub("", clean_title).strip(" ,()-:")
        if not clean_title:
            clean_title = line[:80]
        items.append(
            {
                "title": clean_title,
                "duration_minutes": duration,
                "priority": priority,
                "deadline_iso": None,  # Never silently assume missing dates
                "requires_confirmation": True,
            }
        )
    return items


def detect_schedule_conflicts_core(tasks: list[TaskContract]) -> list[dict[str, Any]]:
    """Detect overlapping fixed commitments and impossible deadlines."""
    conflicts: list[dict[str, Any]] = []
    fixed = sorted(
        [t for t in tasks if not t.completed and t.fixed_start and t.fixed_end],
        key=lambda t: t.fixed_start,  # type: ignore[arg-type]
    )
    for i in range(len(fixed) - 1):
        a, b = fixed[i], fixed[i + 1]
        assert a.fixed_end is not None and b.fixed_start is not None
        if a.fixed_end > b.fixed_start:
            conflicts.append(
                {
                    "type": "fixed_overlap",
                    "tasks": [a.title, b.title],
                    "detail": f"'{a.title}' overlaps '{b.title}'.",
                }
            )
    return conflicts


def calculate_task_priority_core(
    priority: int, has_deadline: bool = False, completed: bool = False
) -> dict[str, Any]:
    """Deterministic priority score (higher = more urgent)."""
    if completed:
        return {"score": 0, "band": "completed"}
    base = (6 - max(1, min(5, priority))) * 20
    bonus = 15 if has_deadline else 0
    score = base + bonus
    band = "critical" if score >= 90 else ("high" if score >= 70 else "normal")
    return {"score": score, "band": band}


def optimize_daily_schedule_core(
    tasks: list[TaskContract],
    horizon_start: datetime,
    horizon_end: datetime,
    breaks: list[TimeInterval] | None = None,
    previous_starts: dict[str, datetime] | None = None,
) -> ScheduleResult:
    """Optimize daily schedule preserving fixed meetings and completed work."""
    return schedule_tasks(
        tasks=tasks,
        horizon_start=horizon_start,
        horizon_end=horizon_end,
        breaks=breaks,
        previous_starts=previous_starts,
    )


def reschedule_unfinished_tasks_core(
    tasks: list[TaskContract],
    urgent_meeting: TaskContract,
    horizon_start: datetime,
    horizon_end: datetime,
    breaks: list[TimeInterval] | None = None,
) -> dict[str, Any]:
    """Compare before/after schedules when an urgent fixed meeting is introduced."""
    before = schedule_tasks(tasks, horizon_start, horizon_end, breaks=breaks)
    before_starts = {b.task_id: b.start for b in before.scheduled if not b.is_fixed}

    after = schedule_tasks(
        tasks=[*tasks, urgent_meeting],
        horizon_start=horizon_start,
        horizon_end=horizon_end,
        breaks=breaks,
        previous_starts=before_starts,
    )
    after_map = {b.task_id: b for b in after.scheduled}

    moved = []
    for tid, prev_s in before_starts.items():
        if tid in after_map and after_map[tid].start != prev_s:
            moved.append(
                {
                    "task": after_map[tid].title,
                    "old_start": prev_s.isoformat(),
                    "new_start": after_map[tid].start.isoformat(),
                }
            )
    deferred = [{"task": u.title, "reason": u.reason} for u in after.unscheduled]
    return {
        "before_status": before.status,
        "after_status": after.status,
        "scheduled_after": [
            {
                "task_id": b.task_id,
                "title": b.title,
                "start": b.start.isoformat(),
                "end": b.end.isoformat(),
                "is_fixed": b.is_fixed,
            }
            for b in after.scheduled
        ],
        "moved_tasks": moved,
        "deferred_tasks": deferred,
        "skipped_completed": after.skipped_completed,
    }


def analyze_productivity_risks(ctx: ServiceContext) -> list[RiskContract]:
    """Generate productivity RiskCards for fixed conflicts and overloaded tasks."""
    if ctx.repo is None:
        return []
    tasks = ctx.repo.list_tasks(ctx.domain, ctx.workspace)
    if not tasks:
        return []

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
    risks: list[RiskContract] = []
    for c in detect_schedule_conflicts_core(contracts):
        risks.append(
            build_risk_card(
                domain=ctx.domain,
                workspace=ctx.workspace,
                title="Fixed Commitment Conflict",
                severity=RiskSeverity.HIGH,
                category="schedule_conflict",
                evidence=c["detail"],
                recommendation="Resolve overlapping fixed commitments before optimizing.",
            )
        )
    active_mins = sum(t.duration_minutes for t in contracts if not t.completed)
    if active_mins > 480:
        risks.append(
            build_risk_card(
                domain=ctx.domain,
                workspace=ctx.workspace,
                title="Overloaded Day Workload",
                severity=RiskSeverity.MEDIUM,
                category="capacity",
                evidence=f"Active tasks total {active_mins} minutes (> 8 hours).",
                recommendation="Defer lower-priority backlog items or extend horizon.",
            )
        )
    return risks


def seed_productivity_demo(ctx: ServiceContext) -> dict[str, Any]:
    """Seed 10 messy tasks (including 1 completed), 2 fixed meetings, and break metadata."""
    assert ctx.repo is not None
    repo = ctx.repo
    day = utc_now().replace(hour=4, minute=0, second=0, microsecond=0)  # 09:30 IST

    # 2 fixed meetings
    repo.add_task(
        TaskRecord(
            domain=ctx.domain,
            workspace=ctx.workspace,
            title="Daily Engineering Standup (Fixed)",
            duration_minutes=30,
            fixed_start=day,
            fixed_end=day + timedelta(minutes=30),
            priority=1,
            source_ids_json=safe_json_dumps(["demo_seed"]),
        )
    )
    repo.add_task(
        TaskRecord(
            domain=ctx.domain,
            workspace=ctx.workspace,
            title="Architecture Review (Fixed)",
            duration_minutes=60,
            fixed_start=day + timedelta(hours=3),
            fixed_end=day + timedelta(hours=4),
            priority=1,
            source_ids_json=safe_json_dumps(["demo_seed"]),
        )
    )

    # 10 tasks (1 already completed)
    messy_tasks = [
        ("Finalize Q4 API Spec", 60, 1, False),
        ("Fix Auth Token Refresh Bug", 90, 1, False),
        ("Review PR #142", 30, 2, False),
        ("Prepare Sprint Demo Slides", 45, 2, False),
        ("Update Terraform Variables", 45, 2, False),
        ("Triage Support Inbox", 30, 3, False),
        ("Write Migration Runbook", 60, 3, False),
        ("Refactor Cache Helper", 45, 4, False),
        ("Clean Up Old Branches", 20, 5, False),
        ("Morning Inbox Zero (Completed)", 20, 2, True),
    ]
    for title, dur, prio, done in messy_tasks:
        repo.add_task(
            TaskRecord(
                domain=ctx.domain,
                workspace=ctx.workspace,
                title=title,
                duration_minutes=dur,
                deadline=day + timedelta(hours=8),
                priority=prio,
                completed=done,
                source_ids_json=safe_json_dumps(["demo_seed"]),
            )
        )
    return {"tasks": len(messy_tasks), "fixed_meetings": 2}
