"""Streamlit session state and ServiceContext bootstrapping."""

from __future__ import annotations

from dataclasses import replace
from uuid import uuid4

import streamlit as st

from starterkit.config import AppConfig, load_config
from starterkit.core.approvals import ApprovalService
from starterkit.core.plugins import (
    DomainPlugin,
    PluginRegistry,
    ServiceContext,
    build_default_registry,
)
from starterkit.db.repository import Repository
from starterkit.services.storage import LocalStorageAdapter, S3StorageAdapter, StorageAdapter


@st.cache_resource
def get_repository(database_url: str) -> Repository:
    return Repository(database_url)


@st.cache_resource
def get_registry() -> PluginRegistry:
    return build_default_registry()


def build_storage(cfg: AppConfig) -> StorageAdapter:
    if cfg.storage_provider == "s3" and cfg.s3_bucket:
        return S3StorageAdapter(
            bucket=cfg.s3_bucket,
            prefix=cfg.s3_prefix,
            region=cfg.aws_region,
            max_upload_bytes=cfg.max_upload_bytes,
        )
    return LocalStorageAdapter(
        root_dir=cfg.data_dir / "uploads",
        max_upload_bytes=cfg.max_upload_bytes,
    )


def init_ui_session(default_cfg: AppConfig | None = None) -> tuple[DomainPlugin, ServiceContext]:
    """Initialize transient Streamlit state and return active (DomainPlugin, ServiceContext)."""
    cfg = default_cfg or load_config()
    registry = get_registry()

    if "ui_domain" not in st.session_state:
        st.session_state["ui_domain"] = (
            cfg.app_domain if cfg.app_domain in registry.list_ids() else "productivity"
        )
    if "ui_workspace" not in st.session_state:
        st.session_state["ui_workspace"] = "default"
    if "ui_agent_mode" not in st.session_state:
        st.session_state["ui_agent_mode"] = cfg.agent_mode
    if "ui_session_ids" not in st.session_state:
        st.session_state["ui_session_ids"] = {}

    domain = str(st.session_state["ui_domain"])
    workspace = str(st.session_state["ui_workspace"]).strip() or "default"
    agent_mode = str(st.session_state["ui_agent_mode"])

    session_key = f"{domain}:{workspace}"
    session_ids: dict[str, str] = st.session_state["ui_session_ids"]
    if session_key not in session_ids:
        session_ids[session_key] = uuid4().hex

    active_cfg = replace(cfg, app_domain=domain, agent_mode=agent_mode)
    repo = get_repository(active_cfg.database_url)
    repo.ensure_workspace(domain, workspace)
    storage = build_storage(active_cfg)
    approvals = ApprovalService(repo)

    ctx = ServiceContext(
        config=active_cfg,
        domain=domain,
        workspace=workspace,
        session_id=session_ids[session_key],
        repo=repo,
        storage=storage,
        approval_service=approvals,
    )
    return registry.get(domain), ctx
