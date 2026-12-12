"""Common Pydantic v2 contracts shared across all domain plugins."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any
from uuid import uuid4
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field, field_validator, model_validator


def utc_now() -> datetime:
    """Return current timezone-aware UTC datetime."""
    return datetime.now(UTC)


def ensure_utc(dt: datetime | None, default_tz: str = "Asia/Kolkata") -> datetime | None:
    """Normalize a datetime to UTC; naive datetimes are interpreted in `default_tz`."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=ZoneInfo(default_tz)).astimezone(UTC)
    return dt.astimezone(UTC)


def to_local_tz(dt: datetime, tz_name: str = "Asia/Kolkata") -> datetime:
    """Convert a datetime to the target local timezone."""
    utc_dt = ensure_utc(dt, tz_name)
    assert utc_dt is not None
    return utc_dt.astimezone(ZoneInfo(tz_name))


class RiskSeverity(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class ActionStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXECUTING = "executing"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class ToolStatus(StrEnum):
    STARTED = "started"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class TimeInterval(BaseModel):
    """Validated half-open time interval [start, end) stored in UTC."""

    start: datetime
    end: datetime

    @field_validator("start", "end", mode="before")
    @classmethod
    def _normalize_utc(cls, v: Any) -> Any:
        if isinstance(v, datetime):
            return ensure_utc(v)
        return v

    @model_validator(mode="after")
    def _validate_order(self) -> TimeInterval:
        start_utc = ensure_utc(self.start)
        end_utc = ensure_utc(self.end)
        assert start_utc is not None and end_utc is not None
        if end_utc <= start_utc:
            raise ValueError(
                f"Invalid interval: end ({end_utc}) must be after start ({start_utc})."
            )
        self.start = start_utc
        self.end = end_utc
        return self


class DocumentContract(BaseModel):
    """Typed document metadata contract."""

    id: str = Field(default_factory=lambda: uuid4().hex)
    domain: str = Field(min_length=1)
    workspace: str = Field(min_length=1)
    filename: str = Field(min_length=1)
    sha256: str = Field(min_length=64, max_length=64)
    mime_type: str = Field(min_length=1)
    size_bytes: int = Field(ge=0)
    storage_uri: str = Field(min_length=1)
    source_metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=utc_now)


class TaskContract(BaseModel):
    """Typed task/commitment contract for scheduling and tracking."""

    id: str = Field(default_factory=lambda: uuid4().hex)
    domain: str = Field(min_length=1)
    workspace: str = Field(min_length=1)
    title: str = Field(min_length=1)
    duration_minutes: int = Field(ge=0)
    deadline: datetime | None = None
    fixed_start: datetime | None = None
    fixed_end: datetime | None = None
    dependencies: list[str] = Field(default_factory=list)
    priority: int = Field(default=3, ge=1, le=5)
    optional: bool = False
    completed: bool = False
    source_ids: list[str] = Field(default_factory=list)

    @field_validator("deadline", "fixed_start", "fixed_end", mode="before")
    @classmethod
    def _normalize_dates(cls, v: Any) -> Any:
        if isinstance(v, datetime):
            return ensure_utc(v)
        return v

    @model_validator(mode="after")
    def _validate_fixed_window(self) -> TaskContract:
        if (self.fixed_start is None) != (self.fixed_end is None):
            raise ValueError("fixed_start and fixed_end must both be set or both be None.")
        if self.fixed_start is not None and self.fixed_end is not None:
            if self.fixed_end <= self.fixed_start:
                raise ValueError("Invalid fixed interval: fixed_end must be after fixed_start.")
        return self


class RiskContract(BaseModel):
    """Typed risk card contract."""

    id: str = Field(default_factory=lambda: uuid4().hex)
    domain: str = Field(min_length=1)
    workspace: str = Field(min_length=1)
    title: str = Field(min_length=1)
    severity: RiskSeverity
    category: str = Field(default="general", min_length=1)
    evidence: str = Field(min_length=1)
    source_ids: list[str] = Field(default_factory=list)
    recommendation: str = ""
    created_at: datetime = Field(default_factory=utc_now)


class ProposedActionContract(BaseModel):
    """Typed proposed action requiring human approval."""

    id: str = Field(default_factory=lambda: uuid4().hex)
    domain: str = Field(min_length=1)
    workspace: str = Field(min_length=1)
    action_type: str = Field(min_length=1)
    title: str = Field(min_length=1)
    payload: dict[str, Any] = Field(default_factory=dict)
    status: ActionStatus = ActionStatus.PENDING
    idempotency_key: str = Field(min_length=1)
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)
    error_message: str | None = None


class ToolEventContract(BaseModel):
    """Typed tool execution trace event (no raw secrets)."""

    id: str = Field(default_factory=lambda: uuid4().hex)
    domain: str = Field(min_length=1)
    workspace: str = Field(min_length=1)
    session_id: str = Field(min_length=1)
    tool_name: str = Field(min_length=1)
    status: ToolStatus
    duration_ms: float = Field(ge=0.0)
    safe_summary: str = ""
    created_at: datetime = Field(default_factory=utc_now)


class Metric(BaseModel):
    """KPI metric card specification."""

    label: str = Field(min_length=1)
    value: str = Field(min_length=1)
    delta: str | None = None
    help_text: str | None = None
    tone: str = "neutral"  # neutral | good | warn | danger


class ChartSpec(BaseModel):
    """Typed chart specification rendered by the shared UI."""

    title: str = Field(min_length=1)
    chart_type: str = Field(pattern="^(bar|line|area|scatter|pie)$")
    data: list[dict[str, Any]] = Field(default_factory=list)
    x: str | None = None
    y: str | None = None
    color: str | None = None
    y_label: str | None = None
