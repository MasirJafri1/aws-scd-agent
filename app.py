"""Streamlit multipage entrypoint for LifeOps — Productivity Agent."""

from __future__ import annotations

import streamlit as st

from starterkit.ui.context import get_registry, init_ui_session
from starterkit.ui.pages import (
    make_page_runner,
    render_actions_page,
    render_activity_page,
    render_agent_page,
    render_documents_page,
    render_overview_page,
    render_planner_page,
    render_sidebar,
)
from starterkit.ui.theme import inject_lifeops_theme


def main() -> None:
    st.set_page_config(
        page_title="LifeOps — AI Productivity Workspace",
        page_icon="⚡",
        layout="wide",
    )
    inject_lifeops_theme()

    registry = get_registry()
    plugin, ctx = init_ui_session()
    render_sidebar(plugin, ctx, registry)

    pages = [
        st.Page(
            make_page_runner(render_overview_page, plugin, ctx),
            title="Command Center",
            icon="⚡",
            url_path="overview",
            default=True,
        ),
        st.Page(
            make_page_runner(render_agent_page, plugin, ctx),
            title="Assistant",
            icon="💬",
            url_path="agent",
        ),
        st.Page(
            make_page_runner(render_documents_page, plugin, ctx),
            title="Notes & Imports",
            icon="📄",
            url_path="documents",
        ),
        st.Page(
            make_page_runner(render_planner_page, plugin, ctx),
            title="Daily Planner",
            icon="🗓️",
            url_path="planner",
        ),
        st.Page(
            make_page_runner(render_actions_page, plugin, ctx),
            title="Approvals",
            icon="✅",
            url_path="actions",
        ),
        st.Page(
            make_page_runner(render_activity_page, plugin, ctx),
            title="Activity",
            icon="📜",
            url_path="activity",
        ),
    ]
    nav = st.navigation(pages)
    nav.run()


if __name__ == "__main__":
    main()
