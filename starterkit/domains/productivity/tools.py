"""LifeOps Strands @tool definitions."""

from __future__ import annotations

import json
from datetime import timedelta
from typing import Any

from strands import tool

from starterkit.core.plugins import ServiceContext
from starterkit.domains.productivity.rules import (
    calculate_task_priority_core,
    detect_schedule_conflicts_core,
    extract_tasks_from_text_core,
    optimize_daily_schedule_core,
    reschedule_unfinished_tasks_core,
)
from starterkit.schemas.common import TaskContract, utc_now


def _load_contracts(ctx: ServiceContext) -> list[TaskContract]:
    assert ctx.repo is not None
    return [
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
        for t in ctx.repo.list_tasks(ctx.domain, ctx.workspace)
    ]


def build_productivity_tools(ctx: ServiceContext) -> list[Any]:
    """Build session-scoped LifeOps tools."""

    @tool
    def extract_tasks_from_text(raw_text: str) -> list[dict[str, Any]]:
        """Extract candidate tasks from messy text (requires confirmation; no guessed dates)."""
        return extract_tasks_from_text_core(raw_text)

    @tool
    def get_pending_tasks() -> list[dict[str, Any]]:
        """Return all unfinished tasks and fixed meetings in the current workspace."""
        assert ctx.repo is not None
        tasks = ctx.repo.list_tasks(ctx.domain, ctx.workspace, include_completed=False)
        return [
            {
                "id": t.id,
                "title": t.title,
                "duration_minutes": t.duration_minutes,
                "priority": t.priority,
                "is_fixed": t.fixed_start is not None,
            }
            for t in tasks
        ]

    @tool
    def detect_schedule_conflicts() -> list[dict[str, Any]]:
        """Detect overlapping fixed meetings or schedule conflicts."""
        return detect_schedule_conflicts_core(_load_contracts(ctx))

    @tool
    def calculate_task_priority(priority: int, has_deadline: bool = False) -> dict[str, Any]:
        """Compute deterministic task priority score and band."""
        return calculate_task_priority_core(priority=priority, has_deadline=has_deadline)

    @tool
    def optimize_daily_schedule() -> dict[str, Any]:
        """Optimize daily schedule using OR-Tools CP-SAT."""
        contracts = _load_contracts(ctx)
        h_start = utc_now().replace(hour=4, minute=0, second=0, microsecond=0)
        h_end = h_start + timedelta(hours=10)
        res = optimize_daily_schedule_core(contracts, h_start, h_end)
        return {
            "status": res.status,
            "scheduled": [
                {
                    "title": b.title,
                    "start": b.start.isoformat(),
                    "end": b.end.isoformat(),
                    "is_fixed": b.is_fixed,
                }
                for b in res.scheduled
            ],
            "unscheduled": [{"title": u.title, "reason": u.reason} for u in res.unscheduled],
            "skipped_completed": res.skipped_completed,
        }

    @tool
    def reschedule_unfinished_tasks(
        urgent_title: str = "Urgent 2-Hour Meeting",
        urgent_duration_minutes: int = 120,
    ) -> dict[str, Any]:
        """Introduce an urgent fixed meeting and show moved/deferred flexible tasks."""
        contracts = _load_contracts(ctx)
        h_start = utc_now().replace(hour=4, minute=0, second=0, microsecond=0)
        h_end = h_start + timedelta(hours=10)
        urgent = TaskContract(
            id="urgent-meeting",
            domain=ctx.domain,
            workspace=ctx.workspace,
            title=urgent_title,
            duration_minutes=urgent_duration_minutes,
            fixed_start=h_start + timedelta(minutes=60),
            fixed_end=h_start + timedelta(minutes=60 + urgent_duration_minutes),
            priority=1,
        )
        return reschedule_unfinished_tasks_core(contracts, urgent, h_start, h_end)

    @tool
    def draft_email(recipient: str, subject: str, body: str) -> dict[str, Any]:
        """Propose an email draft for human approval (never sends externally)."""
        assert ctx.approval_service is not None
        action = ctx.approval_service.propose_action(
            domain=ctx.domain,
            workspace=ctx.workspace,
            action_type="export_draft",
            title=f"Email Draft: {subject}",
            payload={"recipient": recipient, "subject": subject, "body": body},
            idempotency_key=f"email-{recipient}-{subject[:20]}",
        )
        return {"action_id": action.id, "status": action.status, "title": action.title}

    @tool
    def propose_calendar_event(title: str, start_iso: str, end_iso: str) -> dict[str, Any]:
        """Propose a local calendar event for human approval."""
        assert ctx.approval_service is not None
        action = ctx.approval_service.propose_action(
            domain=ctx.domain,
            workspace=ctx.workspace,
            action_type="create_calendar_event",
            title=f"Calendar Event: {title}",
            payload={"title": title, "start": start_iso, "end": end_iso},
            idempotency_key=f"cal-{title[:20]}-{start_iso}",
        )
        return {"action_id": action.id, "status": action.status, "title": action.title}

    return [
        extract_tasks_from_text,
        get_pending_tasks,
        detect_schedule_conflicts,
        calculate_task_priority,
        optimize_daily_schedule,
        reschedule_unfinished_tasks,
        draft_email,
        propose_calendar_event,
    ]
