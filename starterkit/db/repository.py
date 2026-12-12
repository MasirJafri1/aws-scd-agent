"""SQLModel repository enforcing workspace + domain isolation and transactional writes."""

from __future__ import annotations

import json
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import event
from sqlmodel import Session, SQLModel, create_engine, delete, select

from starterkit.db.models import (
    ActionRecord,
    ChatMessageRecord,
    DocumentRecord,
    DomainRecord,
    RiskRecord,
    TaskRecord,
    ToolEventRecord,
    WorkspaceRecord,
)
from starterkit.schemas.common import ActionStatus, ToolStatus, utc_now


def _json_default(obj: Any) -> Any:
    if isinstance(obj, Decimal):
        return str(obj)
    if isinstance(obj, datetime):
        return obj.isoformat()
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


def safe_json_dumps(data: Any) -> str:
    return json.dumps(data, default=_json_default, ensure_ascii=False)


class Repository:
    """Thread-safe, short-lived session repository scoped by domain and workspace."""

    def __init__(self, database_url: str = "sqlite:///data/app.db") -> None:
        self.database_url = database_url
        if database_url.startswith("sqlite:///") and database_url != "sqlite:///:memory:":
            db_path = Path(database_url.removeprefix("sqlite:///"))
            db_path.parent.mkdir(parents=True, exist_ok=True)

        connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
        self.engine = create_engine(database_url, echo=False, connect_args=connect_args)

        if database_url.startswith("sqlite"):
            @event.listens_for(self.engine, "connect")
            def _enable_sqlite_fks(dbapi_conn: Any, _connection_record: Any) -> None:
                cursor = dbapi_conn.cursor()
                cursor.execute("PRAGMA foreign_keys=ON")
                cursor.close()

        SQLModel.metadata.create_all(self.engine)

    # ---- Workspaces ----
    def ensure_workspace(self, domain: str, workspace: str) -> WorkspaceRecord:
        with Session(self.engine) as session:
            existing = session.exec(
                select(WorkspaceRecord).where(
                    WorkspaceRecord.domain == domain,
                    WorkspaceRecord.name == workspace,
                )
            ).first()
            if existing:
                return existing
            ws = WorkspaceRecord(domain=domain, name=workspace)
            session.add(ws)
            session.commit()
            session.refresh(ws)
            return ws

    def reset_workspace(self, domain: str, workspace: str) -> None:
        """Explicitly clear all records for a single (domain, workspace) scope."""
        with Session(self.engine) as session:
            for model in (
                ToolEventRecord,
                ChatMessageRecord,
                ActionRecord,
                RiskRecord,
                TaskRecord,
                DomainRecord,
                DocumentRecord,
            ):
                session.exec(
                    delete(model).where(
                        model.domain == domain,
                        model.workspace == workspace,
                    )
                )
            session.commit()

    # ---- Documents ----
    def add_document(self, doc: DocumentRecord) -> DocumentRecord:
        with Session(self.engine) as session:
            session.add(doc)
            session.commit()
            session.refresh(doc)
            return doc

    def get_document(self, doc_id: str, domain: str, workspace: str) -> DocumentRecord | None:
        with Session(self.engine) as session:
            return session.exec(
                select(DocumentRecord).where(
                    DocumentRecord.id == doc_id,
                    DocumentRecord.domain == domain,
                    DocumentRecord.workspace == workspace,
                )
            ).first()

    def find_document_by_hash(
        self, sha256: str, domain: str, workspace: str
    ) -> DocumentRecord | None:
        with Session(self.engine) as session:
            return session.exec(
                select(DocumentRecord).where(
                    DocumentRecord.sha256 == sha256,
                    DocumentRecord.domain == domain,
                    DocumentRecord.workspace == workspace,
                )
            ).first()

    def list_documents(self, domain: str, workspace: str) -> list[DocumentRecord]:
        with Session(self.engine) as session:
            return list(
                session.exec(
                    select(DocumentRecord)
                    .where(
                        DocumentRecord.domain == domain,
                        DocumentRecord.workspace == workspace,
                    )
                    .order_by(DocumentRecord.created_at.desc())
                ).all()
            )

    def update_document_status(
        self, doc_id: str, domain: str, workspace: str, status: str
    ) -> DocumentRecord | None:
        with Session(self.engine) as session:
            doc = session.exec(
                select(DocumentRecord).where(
                    DocumentRecord.id == doc_id,
                    DocumentRecord.domain == domain,
                    DocumentRecord.workspace == workspace,
                )
            ).first()
            if not doc:
                return None
            doc.status = status
            session.add(doc)
            session.commit()
            session.refresh(doc)
            return doc

    # ---- Domain Records ----
    def add_domain_record(
        self,
        domain: str,
        workspace: str,
        record_type: str,
        payload: dict[str, Any],
        external_key: str = "",
        verified: bool = True,
        source_document_id: str | None = None,
    ) -> DomainRecord:
        rec = DomainRecord(
            domain=domain,
            workspace=workspace,
            record_type=record_type,
            external_key=external_key,
            verified=verified,
            payload_json=safe_json_dumps(payload),
            source_document_id=source_document_id,
        )
        with Session(self.engine) as session:
            session.add(rec)
            session.commit()
            session.refresh(rec)
            return rec

    def list_domain_records(
        self,
        domain: str,
        workspace: str,
        record_type: str | None = None,
        verified_only: bool = True,
    ) -> list[DomainRecord]:
        with Session(self.engine) as session:
            stmt = select(DomainRecord).where(
                DomainRecord.domain == domain,
                DomainRecord.workspace == workspace,
            )
            if record_type is not None:
                stmt = stmt.where(DomainRecord.record_type == record_type)
            if verified_only:
                stmt = stmt.where(DomainRecord.verified == True)  # noqa: E712
            return list(session.exec(stmt.order_by(DomainRecord.created_at.asc())).all())

    def verify_domain_record(
        self, record_id: str, domain: str, workspace: str, payload: dict[str, Any] | None = None
    ) -> DomainRecord | None:
        with Session(self.engine) as session:
            rec = session.exec(
                select(DomainRecord).where(
                    DomainRecord.id == record_id,
                    DomainRecord.domain == domain,
                    DomainRecord.workspace == workspace,
                )
            ).first()
            if not rec:
                return None
            rec.verified = True
            if payload is not None:
                rec.payload_json = safe_json_dumps(payload)
            rec.updated_at = utc_now()
            session.add(rec)
            session.commit()
            session.refresh(rec)
            return rec

    # ---- Tasks ----
    def add_task(self, task: TaskRecord) -> TaskRecord:
        with Session(self.engine) as session:
            session.add(task)
            session.commit()
            session.refresh(task)
            return task

    def list_tasks(
        self, domain: str, workspace: str, include_completed: bool = True
    ) -> list[TaskRecord]:
        with Session(self.engine) as session:
            stmt = select(TaskRecord).where(
                TaskRecord.domain == domain,
                TaskRecord.workspace == workspace,
            )
            if not include_completed:
                stmt = stmt.where(TaskRecord.completed == False)  # noqa: E712
            return list(session.exec(stmt.order_by(TaskRecord.priority.asc())).all())

    def mark_task_completed(
        self, task_id: str, domain: str, workspace: str, completed: bool = True
    ) -> TaskRecord | None:
        with Session(self.engine) as session:
            task = session.exec(
                select(TaskRecord).where(
                    TaskRecord.id == task_id,
                    TaskRecord.domain == domain,
                    TaskRecord.workspace == workspace,
                )
            ).first()
            if not task:
                return None
            task.completed = completed
            session.add(task)
            session.commit()
            session.refresh(task)
            return task

    # ---- Risks ----
    def replace_risks(
        self, domain: str, workspace: str, risks: list[RiskRecord]
    ) -> list[RiskRecord]:
        with Session(self.engine) as session:
            session.exec(
                delete(RiskRecord).where(
                    RiskRecord.domain == domain,
                    RiskRecord.workspace == workspace,
                )
            )
            for risk in risks:
                session.add(risk)
            session.commit()
            return self.list_risks(domain, workspace)

    def list_risks(self, domain: str, workspace: str) -> list[RiskRecord]:
        with Session(self.engine) as session:
            return list(
                session.exec(
                    select(RiskRecord)
                    .where(
                        RiskRecord.domain == domain,
                        RiskRecord.workspace == workspace,
                    )
                    .order_by(RiskRecord.created_at.desc())
                ).all()
            )

    # ---- Actions ----
    def add_action(self, action: ActionRecord) -> ActionRecord:
        with Session(self.engine) as session:
            existing = session.exec(
                select(ActionRecord).where(
                    ActionRecord.domain == action.domain,
                    ActionRecord.workspace == action.workspace,
                    ActionRecord.idempotency_key == action.idempotency_key,
                )
            ).first()
            if existing:
                return existing
            session.add(action)
            session.commit()
            session.refresh(action)
            return action

    def get_action(self, action_id: str, domain: str, workspace: str) -> ActionRecord | None:
        with Session(self.engine) as session:
            return session.exec(
                select(ActionRecord).where(
                    ActionRecord.id == action_id,
                    ActionRecord.domain == domain,
                    ActionRecord.workspace == workspace,
                )
            ).first()

    def list_actions(self, domain: str, workspace: str) -> list[ActionRecord]:
        with Session(self.engine) as session:
            return list(
                session.exec(
                    select(ActionRecord)
                    .where(
                        ActionRecord.domain == domain,
                        ActionRecord.workspace == workspace,
                    )
                    .order_by(ActionRecord.created_at.desc())
                ).all()
            )

    def update_action_status(
        self,
        action_id: str,
        domain: str,
        workspace: str,
        status: ActionStatus,
        error_message: str | None = None,
    ) -> ActionRecord | None:
        with Session(self.engine) as session:
            action = session.exec(
                select(ActionRecord).where(
                    ActionRecord.id == action_id,
                    ActionRecord.domain == domain,
                    ActionRecord.workspace == workspace,
                )
            ).first()
            if not action:
                return None
            action.status = status.value
            action.error_message = error_message
            action.updated_at = utc_now()
            session.add(action)
            session.commit()
            session.refresh(action)
            return action

    # ---- Chat Messages ----
    def add_chat_message(
        self, domain: str, workspace: str, session_id: str, role: str, content: str
    ) -> ChatMessageRecord:
        msg = ChatMessageRecord(
            domain=domain,
            workspace=workspace,
            session_id=session_id,
            role=role,
            content=content,
        )
        with Session(self.engine) as session:
            session.add(msg)
            session.commit()
            session.refresh(msg)
            return msg

    def list_chat_messages(
        self, domain: str, workspace: str, session_id: str, limit: int = 50
    ) -> list[ChatMessageRecord]:
        with Session(self.engine) as session:
            rows = list(
                session.exec(
                    select(ChatMessageRecord)
                    .where(
                        ChatMessageRecord.domain == domain,
                        ChatMessageRecord.workspace == workspace,
                        ChatMessageRecord.session_id == session_id,
                    )
                    .order_by(ChatMessageRecord.created_at.desc())
                    .limit(limit)
                ).all()
            )
            rows.reverse()
            return rows

    def clear_chat_session(self, domain: str, workspace: str, session_id: str) -> None:
        with Session(self.engine) as session:
            session.exec(
                delete(ChatMessageRecord).where(
                    ChatMessageRecord.domain == domain,
                    ChatMessageRecord.workspace == workspace,
                    ChatMessageRecord.session_id == session_id,
                )
            )
            session.commit()

    # ---- Tool Events ----
    def add_tool_event(
        self,
        domain: str,
        workspace: str,
        session_id: str,
        tool_name: str,
        status: ToolStatus,
        duration_ms: float = 0.0,
        safe_summary: str = "",
    ) -> ToolEventRecord:
        ev = ToolEventRecord(
            domain=domain,
            workspace=workspace,
            session_id=session_id,
            tool_name=tool_name,
            status=status.value,
            duration_ms=duration_ms,
            safe_summary=safe_summary[:500],
        )
        with Session(self.engine) as session:
            session.add(ev)
            session.commit()
            session.refresh(ev)
            return ev

    def list_tool_events(
        self, domain: str, workspace: str, session_id: str | None = None, limit: int = 100
    ) -> list[ToolEventRecord]:
        with Session(self.engine) as session:
            stmt = select(ToolEventRecord).where(
                ToolEventRecord.domain == domain,
                ToolEventRecord.workspace == workspace,
            )
            if session_id is not None:
                stmt = stmt.where(ToolEventRecord.session_id == session_id)
            return list(
                session.exec(stmt.order_by(ToolEventRecord.created_at.desc()).limit(limit)).all()
            )
