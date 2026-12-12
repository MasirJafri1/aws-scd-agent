"""Action approval lifecycle and idempotent internal execution service."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import datetime
from typing import Any
from uuid import uuid4

from starterkit.db.models import ActionRecord, TaskRecord
from starterkit.db.repository import Repository, safe_json_dumps
from starterkit.schemas.common import ActionStatus, ensure_utc


class ActionError(Exception):
    """Base error for approval lifecycle operations."""


class ActionAccessError(ActionError):
    """Raised when an action does not exist in the caller's domain/workspace."""


class ActionStateError(ActionError):
    """Raised when an invalid state transition is attempted."""


ActionHandler = Callable[[Repository, ActionRecord, dict[str, Any]], dict[str, Any]]


def _handle_create_task(
    repo: Repository, action: ActionRecord, payload: dict[str, Any]
) -> dict[str, Any]:
    deadline_raw = payload.get("deadline")
    fixed_start_raw = payload.get("fixed_start")
    fixed_end_raw = payload.get("fixed_end")
    task = TaskRecord(
        domain=action.domain,
        workspace=action.workspace,
        title=str(payload["title"]),
        duration_minutes=int(payload.get("duration_minutes", 30)),
        deadline=ensure_utc(datetime.fromisoformat(deadline_raw)) if deadline_raw else None,
        fixed_start=ensure_utc(datetime.fromisoformat(fixed_start_raw))
        if fixed_start_raw
        else None,
        fixed_end=ensure_utc(datetime.fromisoformat(fixed_end_raw)) if fixed_end_raw else None,
        dependencies_json=safe_json_dumps(payload.get("dependencies", [])),
        priority=int(payload.get("priority", 3)),
        optional=bool(payload.get("optional", False)),
        source_ids_json=safe_json_dumps(payload.get("source_ids", [action.id])),
    )
    saved = repo.add_task(task)
    return {"created_task_id": saved.id, "title": saved.title}


def _handle_export_draft(
    repo: Repository, action: ActionRecord, payload: dict[str, Any]
) -> dict[str, Any]:
    rec = repo.add_domain_record(
        domain=action.domain,
        workspace=action.workspace,
        record_type="exported_draft",
        external_key=action.idempotency_key,
        verified=True,
        payload={
            "title": action.title,
            "recipient": payload.get("recipient", ""),
            "subject": payload.get("subject", action.title),
            "body": payload.get("body", ""),
            "action_id": action.id,
        },
    )
    return {"draft_record_id": rec.id, "status": "saved_locally"}


def _handle_create_calendar_event(
    repo: Repository, action: ActionRecord, payload: dict[str, Any]
) -> dict[str, Any]:
    rec = repo.add_domain_record(
        domain=action.domain,
        workspace=action.workspace,
        record_type="calendar_event",
        external_key=action.idempotency_key,
        verified=True,
        payload={
            "title": payload.get("title", action.title),
            "start": payload.get("start"),
            "end": payload.get("end"),
            "notes": payload.get("notes", ""),
            "action_id": action.id,
        },
    )
    return {"calendar_event_id": rec.id, "title": payload.get("title", action.title)}


DEFAULT_INTERNAL_HANDLERS: dict[str, ActionHandler] = {
    "create_task": _handle_create_task,
    "export_draft": _handle_export_draft,
    "create_calendar_event": _handle_create_calendar_event,
}


class ApprovalService:
    """Enforces pending -> approved/rejected -> executing -> succeeded/failed transitions."""

    def __init__(
        self,
        repo: Repository,
        handlers: dict[str, ActionHandler] | None = None,
    ) -> None:
        self.repo = repo
        self.handlers = handlers or dict(DEFAULT_INTERNAL_HANDLERS)

    def propose_action(
        self,
        domain: str,
        workspace: str,
        action_type: str,
        title: str,
        payload: dict[str, Any],
        idempotency_key: str | None = None,
    ) -> ActionRecord:
        """Create a pending action proposal; idempotent on (domain, workspace, idempotency_key)."""
        if action_type not in self.handlers:
            raise ActionError(
                f"Unsupported internal action_type '{action_type}'. "
                "External connectors are disabled in MVP."
            )
        key = idempotency_key or uuid4().hex
        action = ActionRecord(
            domain=domain,
            workspace=workspace,
            action_type=action_type,
            title=title,
            payload_json=safe_json_dumps(payload),
            status=ActionStatus.PENDING.value,
            idempotency_key=key,
        )
        return self.repo.add_action(action)

    def reject_action(self, action_id: str, domain: str, workspace: str) -> ActionRecord:
        """Reject a pending action so it can never be executed."""
        action = self.repo.get_action(action_id, domain, workspace)
        if not action:
            raise ActionAccessError(
                f"Action '{action_id}' not found in domain '{domain}', workspace '{workspace}'."
            )
        if action.status in {
            ActionStatus.EXECUTING.value,
            ActionStatus.SUCCEEDED.value,
        }:
            raise ActionStateError(f"Cannot reject action in status '{action.status}'.")
        updated = self.repo.update_action_status(
            action_id, domain, workspace, ActionStatus.REJECTED
        )
        assert updated is not None
        return updated

    def approve_and_execute(
        self, action_id: str, domain: str, workspace: str
    ) -> tuple[ActionRecord, dict[str, Any]]:
        """Approve and execute a pending action idempotently."""
        action = self.repo.get_action(action_id, domain, workspace)
        if not action:
            raise ActionAccessError(
                f"Action '{action_id}' not found in domain '{domain}', workspace '{workspace}'."
            )

        if action.status == ActionStatus.REJECTED.value:
            raise ActionStateError("Rejected actions cannot be executed.")
        if action.status == ActionStatus.SUCCEEDED.value:
            return action, {"idempotent_replay": True, "action_id": action.id}
        if action.status == ActionStatus.EXECUTING.value:
            raise ActionStateError("Action is already executing.")

        self.repo.update_action_status(action_id, domain, workspace, ActionStatus.APPROVED)
        self.repo.update_action_status(action_id, domain, workspace, ActionStatus.EXECUTING)

        try:
            handler = self.handlers.get(action.action_type)
            if handler is None:
                raise ActionError(f"No handler registered for '{action.action_type}'.")
            immutable_payload = json.loads(action.payload_json)
            result = handler(self.repo, action, immutable_payload)
            done = self.repo.update_action_status(
                action_id, domain, workspace, ActionStatus.SUCCEEDED
            )
            assert done is not None
            return done, result
        except Exception as exc:
            safe_err = f"{type(exc).__name__}: {str(exc)[:200]}"
            self.repo.update_action_status(
                action_id, domain, workspace, ActionStatus.FAILED, error_message=safe_err
            )
            raise ActionError(safe_err) from exc
