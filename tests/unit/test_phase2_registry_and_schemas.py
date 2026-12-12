"""Phase 2 unit tests: plugin registry, config, and common Pydantic schemas."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from starterkit.config import AppConfig, load_config
from starterkit.core.plugins import (
    PluginRegistry,
    ServiceContext,
    UnknownDomainError,
    build_default_registry,
)
from starterkit.schemas.common import (
    ChartSpec,
    DocumentContract,
    Metric,
    ProposedActionContract,
    RiskContract,
    RiskSeverity,
    TaskContract,
    TimeInterval,
    ToolEventContract,
    ToolStatus,
    to_local_tz,
)


def test_registry_loads_productivity_plugin() -> None:
    registry = build_default_registry()
    ids = registry.list_ids()
    assert ids == ["productivity"]

    cfg = AppConfig()
    for domain_id in ids:
        plugin = registry.get(domain_id)
        assert plugin.id == domain_id
        assert plugin.name == "LifeOps"
        assert plugin.load_prompt()
        ctx = ServiceContext(config=cfg, domain=domain_id, workspace="ws-1", session_id="sess-1")
        assert isinstance(plugin.tool_factory(ctx), list)
        assert isinstance(plugin.risk_analyzer(ctx), list)


def test_registry_invalid_domain_error() -> None:
    registry = build_default_registry()
    with pytest.raises(UnknownDomainError) as exc_info:
        registry.get("nonexistent")
    msg = str(exc_info.value)
    assert "nonexistent" in msg
    assert "productivity" in msg


def test_registry_rejects_duplicate_plugin() -> None:
    registry = build_default_registry()
    prod = registry.get("productivity")
    dup_registry = PluginRegistry([prod])
    with pytest.raises(ValueError, match="Duplicate plugin id"):
        dup_registry.register(prod)


def test_time_interval_validation_and_utc_normalization() -> None:
    # Naive datetimes are interpreted as Asia/Kolkata (+05:30) and stored as UTC
    start_ist = datetime(2026, 12, 11, 10, 0)
    end_ist = datetime(2026, 12, 11, 11, 30)
    interval = TimeInterval(start=start_ist, end=end_ist)
    assert interval.start.tzinfo == UTC
    assert interval.start.hour == 4 and interval.start.minute == 30
    assert to_local_tz(interval.start, "Asia/Kolkata").hour == 10

    with pytest.raises(ValidationError, match="Invalid interval"):
        TimeInterval(start=end_ist, end=start_ist)

    with pytest.raises(ValidationError, match="Invalid interval"):
        TimeInterval(start=start_ist, end=start_ist)


def test_task_contract_rejects_negative_duration_and_bad_fixed_window() -> None:
    now = datetime(2026, 12, 11, 9, 0, tzinfo=UTC)
    task = TaskContract(
        domain="academic",
        workspace="default",
        title="Revise DBMS",
        duration_minutes=60,
        fixed_start=now,
        fixed_end=now + timedelta(hours=1),
    )
    assert task.duration_minutes == 60

    with pytest.raises(ValidationError):
        TaskContract(domain="academic", workspace="default", title="Bad", duration_minutes=-10)

    with pytest.raises(ValidationError, match="fixed_start and fixed_end"):
        TaskContract(
            domain="academic",
            workspace="default",
            title="Half fixed",
            duration_minutes=30,
            fixed_start=now,
        )

    with pytest.raises(ValidationError, match="Invalid fixed interval"):
        TaskContract(
            domain="academic",
            workspace="default",
            title="Reversed",
            duration_minutes=30,
            fixed_start=now,
            fixed_end=now - timedelta(minutes=5),
        )


def test_document_risk_action_tool_metric_chart_contracts() -> None:
    doc = DocumentContract(
        domain="finance",
        workspace="ws-1",
        filename="ledger.csv",
        sha256="a" * 64,
        mime_type="text/csv",
        size_bytes=512,
        storage_uri="local://ws-1/ledger.csv",
    )
    assert doc.size_bytes == 512

    with pytest.raises(ValidationError):
        DocumentContract(
            domain="finance",
            workspace="ws-1",
            filename="bad.csv",
            sha256="short",
            mime_type="text/csv",
            size_bytes=-1,
            storage_uri="local://x",
        )

    risk = RiskContract(
        domain="healthcare",
        workspace="ws-1",
        title="Missing timing",
        severity=RiskSeverity.HIGH,
        evidence="Prescription lacks frequency",
        source_ids=[doc.id],
    )
    assert risk.severity == RiskSeverity.HIGH

    action = ProposedActionContract(
        domain="productivity",
        workspace="ws-1",
        action_type="create_task",
        title="Schedule deep work",
        idempotency_key="key-1",
    )
    assert action.status == "pending"

    event = ToolEventContract(
        domain="academic",
        workspace="ws-1",
        session_id="s1",
        tool_name="calculate_attendance_recovery",
        status=ToolStatus.SUCCEEDED,
        duration_ms=12.5,
        safe_summary="Calculated recovery lectures",
    )
    assert event.duration_ms == 12.5

    metric = Metric(label="Attendance", value="62%", delta="-13%")
    assert metric.label == "Attendance"

    chart = ChartSpec(title="Cashflow", chart_type="bar", data=[{"x": "Jan", "y": 100}])
    assert chart.chart_type == "bar"

    with pytest.raises(ValidationError):
        ChartSpec(title="Bad", chart_type="heatmap")


def test_config_validation(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_TIMEZONE", "Invalid/Zone")
    with pytest.raises(ValueError, match="Invalid APP_TIMEZONE"):
        load_config()

    monkeypatch.setenv("APP_TIMEZONE", "Asia/Kolkata")
    monkeypatch.setenv("AGENT_MODE", "invalid_mode")
    with pytest.raises(ValueError, match="Invalid AGENT_MODE"):
        load_config()
