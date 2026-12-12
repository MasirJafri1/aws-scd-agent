"""Productivity domain Pydantic schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field


class RawCommitmentInput(BaseModel):
    title: str = Field(min_length=1)
    duration_minutes: int = Field(ge=0)
    priority: int = Field(default=3, ge=1, le=5)
    is_fixed: bool = False
    fixed_start_iso: str | None = None
    fixed_end_iso: str | None = None
    deadline_iso: str | None = None
    dependencies: list[str] = Field(default_factory=list)
