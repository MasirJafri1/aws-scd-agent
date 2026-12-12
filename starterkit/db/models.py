"""SQLModel database tables for workspace- and domain-scoped persistence."""

from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from sqlmodel import Field, Index, SQLModel

from starterkit.schemas.common import ActionStatus, RiskSeverity, ToolStatus, utc_now


class WorkspaceRecord(SQLModel, table=True):
    __tablename__ = "workspaces"

    id: str = Field(default_factory=lambda: uuid4().hex, primary_key=True)
    name: str = Field(index=True)
    domain: str = Field(index=True)
    created_at: datetime = Field(default_factory=utc_now)


class DocumentRecord(SQLModel, table=True):
    __tablename__ = "documents"
    __table_args__ = (Index("ix_documents_domain_ws", "domain", "workspace"),)

    id: str = Field(default_factory=lambda: uuid4().hex, primary_key=True)
    domain: str = Field(index=True)
    workspace: str = Field(index=True)
    filename: str
    sha256: str = Field(index=True)
    mime_type: str
    size_bytes: int
    storage_uri: str
    source_metadata_json: str = "{}"
    status: str = Field(default="uploaded")  # uploaded | extracted | confirmed | rejected
    created_at: datetime = Field(default_factory=utc_now)


class DomainRecord(SQLModel, table=True):
    __tablename__ = "domain_records"
    __table_args__ = (
        Index("ix_domain_records_scope", "domain", "workspace", "record_type"),
    )

    id: str = Field(default_factory=lambda: uuid4().hex, primary_key=True)
    domain: str = Field(index=True)
    workspace: str = Field(index=True)
    record_type: str = Field(index=True)
    external_key: str = Field(default="", index=True)
    verified: bool = Field(default=True, index=True)
    payload_json: str = "{}"
    source_document_id: str | None = Field(default=None, foreign_key="documents.id")
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class TaskRecord(SQLModel, table=True):
    __tablename__ = "tasks"
    __table_args__ = (Index("ix_tasks_domain_ws", "domain", "workspace"),)

    id: str = Field(default_factory=lambda: uuid4().hex, primary_key=True)
    domain: str = Field(index=True)
    workspace: str = Field(index=True)
    title: str
    duration_minutes: int = Field(ge=0)
    deadline: datetime | None = None
    fixed_start: datetime | None = None
    fixed_end: datetime | None = None
    dependencies_json: str = "[]"
    priority: int = Field(default=3)
    optional: bool = Field(default=False)
    completed: bool = Field(default=False)
    source_ids_json: str = "[]"
    created_at: datetime = Field(default_factory=utc_now)


class RiskRecord(SQLModel, table=True):
    __tablename__ = "risks"
    __table_args__ = (Index("ix_risks_domain_ws", "domain", "workspace"),)

    id: str = Field(default_factory=lambda: uuid4().hex, primary_key=True)
    domain: str = Field(index=True)
    workspace: str = Field(index=True)
    title: str
    severity: str = Field(default=RiskSeverity.MEDIUM.value)
    category: str = Field(default="general")
    evidence: str
    source_ids_json: str = "[]"
    recommendation: str = ""
    created_at: datetime = Field(default_factory=utc_now)


class ActionRecord(SQLModel, table=True):
    __tablename__ = "actions"
    __table_args__ = (Index("ix_actions_domain_ws", "domain", "workspace"),)

    id: str = Field(default_factory=lambda: uuid4().hex, primary_key=True)
    domain: str = Field(index=True)
    workspace: str = Field(index=True)
    action_type: str
    title: str
    payload_json: str = "{}"
    status: str = Field(default=ActionStatus.PENDING.value, index=True)
    idempotency_key: str = Field(index=True)
    error_message: str | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class ChatMessageRecord(SQLModel, table=True):
    __tablename__ = "chat_messages"
    __table_args__ = (Index("ix_chat_scope", "domain", "workspace", "session_id"),)

    id: str = Field(default_factory=lambda: uuid4().hex, primary_key=True)
    domain: str = Field(index=True)
    workspace: str = Field(index=True)
    session_id: str = Field(index=True)
    role: str  # user | assistant
    content: str
    created_at: datetime = Field(default_factory=utc_now)


class ToolEventRecord(SQLModel, table=True):
    __tablename__ = "tool_events"
    __table_args__ = (Index("ix_tool_events_scope", "domain", "workspace", "session_id"),)

    id: str = Field(default_factory=lambda: uuid4().hex, primary_key=True)
    domain: str = Field(index=True)
    workspace: str = Field(index=True)
    session_id: str = Field(index=True)
    tool_name: str
    status: str = Field(default=ToolStatus.STARTED.value)
    duration_ms: float = Field(default=0.0)
    safe_summary: str = ""
    created_at: datetime = Field(default_factory=utc_now)
