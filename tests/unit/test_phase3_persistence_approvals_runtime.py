"""Phase 3 unit tests: persistence, approvals, session isolation, and runtime adapter."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import text
from sqlmodel import Session
from strands import tool

from starterkit.config import AppConfig
from starterkit.core.approvals import ActionAccessError, ActionStateError, ApprovalService
from starterkit.core.plugins import DomainPlugin, ServiceContext
from starterkit.core.runtime import MAX_INPUT_CHARS, AgentRuntime
from starterkit.db.models import DocumentRecord
from starterkit.db.repository import Repository
from starterkit.schemas.common import ActionStatus, ToolStatus


def test_persistence_survives_restart_and_enforces_isolation(tmp_path: Path) -> None:
    db_file = tmp_path / "test_phase3.db"
    db_url = f"sqlite:///{db_file.as_posix()}"

    repo1 = Repository(db_url)
    with Session(repo1.engine) as sess:
        fk_enabled = sess.exec(text("PRAGMA foreign_keys")).one()
        assert fk_enabled[0] == 1

    repo1.ensure_workspace("academic", "ws-1")
    doc = repo1.add_document(
        DocumentRecord(
            domain="academic",
            workspace="ws-1",
            filename="att.csv",
            sha256="b" * 64,
            mime_type="text/csv",
            size_bytes=100,
            storage_uri="local://ws-1/att.csv",
        )
    )
    repo1.add_domain_record("academic", "ws-1", "attendance", {"subject": "DBMS"}, "DBMS")

    # Simulate process restart by instantiating a fresh Repository
    repo2 = Repository(db_url)
    assert len(repo2.list_documents("academic", "ws-1")) == 1
    assert repo2.get_document(doc.id, "academic", "ws-1") is not None
    # Cross-domain and cross-workspace isolation
    assert repo2.list_documents("finance", "ws-1") == []
    assert repo2.list_documents("academic", "ws-2") == []
    assert repo2.get_document(doc.id, "finance", "ws-1") is None
    assert repo2.list_domain_records("finance", "ws-1") == []


def test_approval_lifecycle_idempotency_and_guards(tmp_path: Path) -> None:
    db_url = f"sqlite:///{(tmp_path / 'approvals.db').as_posix()}"
    repo = Repository(db_url)
    approvals = ApprovalService(repo)

    proposed = approvals.propose_action(
        domain="productivity",
        workspace="ws-1",
        action_type="create_task",
        title="Write unit tests",
        payload={"title": "Write unit tests", "duration_minutes": 45, "priority": 2},
        idempotency_key="task-key-1",
    )
    assert proposed.status == ActionStatus.PENDING.value

    # Duplicate proposal with same idempotency_key returns existing record
    dup = approvals.propose_action(
        domain="productivity",
        workspace="ws-1",
        action_type="create_task",
        title="Write unit tests",
        payload={"title": "Write unit tests", "duration_minutes": 45, "priority": 2},
        idempotency_key="task-key-1",
    )
    assert dup.id == proposed.id

    # Cross-workspace and cross-domain access fail
    with pytest.raises(ActionAccessError):
        approvals.approve_and_execute(proposed.id, "productivity", "ws-other")
    with pytest.raises(ActionAccessError):
        approvals.approve_and_execute(proposed.id, "finance", "ws-1")

    # Approve and execute once
    done, result = approvals.approve_and_execute(proposed.id, "productivity", "ws-1")
    assert done.status == ActionStatus.SUCCEEDED.value
    assert result["title"] == "Write unit tests"
    assert len(repo.list_tasks("productivity", "ws-1")) == 1

    # Duplicate approval does not duplicate task
    done2, result2 = approvals.approve_and_execute(proposed.id, "productivity", "ws-1")
    assert done2.status == ActionStatus.SUCCEEDED.value
    assert result2.get("idempotent_replay") is True
    assert len(repo.list_tasks("productivity", "ws-1")) == 1

    # Rejected action cannot execute
    rejected = approvals.propose_action(
        domain="finance",
        workspace="ws-1",
        action_type="export_draft",
        title="Send reminder",
        payload={"recipient": "acme@example.com", "body": "Reminder"},
        idempotency_key="rej-1",
    )
    approvals.reject_action(rejected.id, "finance", "ws-1")
    with pytest.raises(ActionStateError, match="Rejected actions cannot be executed"):
        approvals.approve_and_execute(rejected.id, "finance", "ws-1")


def test_offline_runtime_tracing_errors_and_session_isolation(tmp_path: Path) -> None:
    db_url = f"sqlite:///{(tmp_path / 'runtime.db').as_posix()}"
    repo = Repository(db_url)
    cfg = AppConfig(agent_mode="offline", database_url=db_url)

    @tool
    def healthy_summary() -> str:
        """Return deterministic summary."""
        return "All 4 subjects tracked."

    @tool
    def failing_tool() -> str:
        """Raise an error for testing."""
        raise RuntimeError("Simulated tool failure")

    prompt_file = tmp_path / "prompt.md"
    prompt_file.write_text("Test prompt", encoding="utf-8")

    plugin_ok = DomainPlugin(
        id="academic",
        name="CampusPilot",
        tagline="Test",
        prompt_path=prompt_file,
        tool_factory=lambda _ctx: [healthy_summary],
        ingestion_schemas={},
        risk_analyzer=lambda _ctx: [],
        dashboard_renderer=lambda _ctx: None,
        demo_loader=lambda _ctx: {},
    )

    ctx1 = ServiceContext(config=cfg, domain="academic", workspace="ws-1", session_id="sess-1")
    ctx1.repo = repo
    rt1 = AgentRuntime(plugin_ok, ctx1)
    res1 = rt1.run_turn("Show summary")

    assert res1.mode == "offline"
    assert "[OFFLINE DEMO MODE" in res1.reply
    assert "All 4 subjects tracked." in res1.reply
    assert len(res1.traces) == 1
    assert res1.traces[0].tool_name == "healthy_summary"
    assert res1.traces[0].status == ToolStatus.SUCCEEDED

    # Session isolation
    assert len(repo.list_chat_messages("academic", "ws-1", "sess-1")) == 2
    assert repo.list_chat_messages("academic", "ws-1", "sess-2") == []
    assert len(repo.list_tool_events("academic", "ws-1", "sess-1")) == 2  # started + succeeded
    assert repo.list_tool_events("academic", "ws-1", "sess-2") == []

    # Oversized input rejected safely
    res_big = rt1.run_turn("x" * (MAX_INPUT_CHARS + 1))
    assert res_big.error == "Input too long"

    # Tool error recorded and returned safely
    plugin_err = DomainPlugin(
        id="academic",
        name="CampusPilot",
        tagline="Test",
        prompt_path=prompt_file,
        tool_factory=lambda _ctx: [failing_tool],
        ingestion_schemas={},
        risk_analyzer=lambda _ctx: [],
        dashboard_renderer=lambda _ctx: None,
        demo_loader=lambda _ctx: {},
    )
    ctx_err = ServiceContext(config=cfg, domain="academic", workspace="ws-1", session_id="sess-err")
    ctx_err.repo = repo
    res_err = AgentRuntime(plugin_err, ctx_err).run_turn("Trigger error")
    assert res_err.error is not None
    assert "Simulated tool failure" in res_err.reply
    events = repo.list_tool_events("academic", "ws-1", "sess-err")
    assert any(e.status == ToolStatus.FAILED.value for e in events)
    _ = SimpleNamespace()  # keep import clean if needed
