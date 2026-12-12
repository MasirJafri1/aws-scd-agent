"""Phase 6 UI tests using Streamlit AppTest for all 6 pages and LifeOps interactions."""

from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest

from starterkit.config import AppConfig
from starterkit.core.approvals import ApprovalService
from starterkit.core.plugins import ServiceContext, build_default_registry
from starterkit.db.repository import Repository


def _make_page_app(page_name: str, db_url: str, data_dir: str) -> AppTest:
    script = f"""
from pathlib import Path
from starterkit.config import AppConfig
from starterkit.ui.context import get_registry, init_ui_session
from starterkit.ui.pages import (
    render_actions_page,
    render_activity_page,
    render_agent_page,
    render_documents_page,
    render_overview_page,
    render_planner_page,
    render_sidebar,
)

cfg = AppConfig(
    app_domain="productivity",
    agent_mode="offline",
    database_url={db_url!r},
    data_dir=Path({data_dir!r}),
)
registry = get_registry()
plugin, ctx = init_ui_session(cfg)
render_sidebar(plugin, ctx, registry)

pages = {{
    "overview": render_overview_page,
    "agent": render_agent_page,
    "documents": render_documents_page,
    "planner": render_planner_page,
    "actions": render_actions_page,
    "activity": render_activity_page,
}}
pages[{page_name!r}](plugin, ctx)
"""
    return AppTest.from_string(script, default_timeout=15)


def test_all_six_pages_load_without_exceptions(tmp_path: Path) -> None:
    db_url = f"sqlite:///{(tmp_path / 'ui.db').as_posix()}"
    data_dir = str(tmp_path / "data")
    for page in ("overview", "agent", "documents", "planner", "actions", "activity"):
        at = _make_page_app(page, db_url, data_dir)
        at.run()
        assert not at.exception, f"Page {page} raised exception: {at.exception}"


def test_agent_chat_and_action_approval_via_ui(tmp_path: Path) -> None:
    db_url = f"sqlite:///{(tmp_path / 'ui_flow.db').as_posix()}"
    data_dir = str(tmp_path / "data")

    repo = Repository(db_url)
    approvals = ApprovalService(repo)
    approvals.propose_action(
        domain="productivity",
        workspace="default",
        action_type="create_task",
        title="Finalize Q4 API Spec",
        payload={"title": "Finalize Q4 API Spec", "duration_minutes": 60, "priority": 1},
        idempotency_key="ui-test-act-1",
    )

    at_act = _make_page_app("actions", db_url, data_dir)
    at_act.run()
    assert not at_act.exception
    approve_btns = [b for b in at_act.button if b.label == "Approve & Execute"]
    assert len(approve_btns) == 1
    approve_btns[0].click().run()
    assert not at_act.exception
    actions = repo.list_actions("productivity", "default")
    assert actions[0].status == "succeeded"

    at_agent = _make_page_app("agent", db_url, data_dir)
    at_agent.run()
    assert not at_agent.exception
    at_agent.chat_input[0].set_value("Hello LifeOps").run()
    assert not at_agent.exception
    assert any("OFFLINE DEMO MODE" in m.value for m in at_agent.markdown)

    msg_count_before = len(at_agent.chat_message)
    at_agent.run()
    assert len(at_agent.chat_message) == msg_count_before
    _ = (AppConfig, ServiceContext, build_default_registry)
