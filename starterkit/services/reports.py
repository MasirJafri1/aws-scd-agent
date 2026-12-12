"""Shared risk card factory and verified CSV/Markdown report exporters."""

from __future__ import annotations

import csv
import io
from typing import Any

from starterkit.schemas.common import Metric, RiskContract, RiskSeverity


def build_risk_card(
    domain: str,
    workspace: str,
    title: str,
    severity: RiskSeverity,
    evidence: str,
    category: str = "general",
    source_ids: list[str] | None = None,
    recommendation: str = "",
) -> RiskContract:
    """Create a validated RiskContract card."""
    return RiskContract(
        domain=domain,
        workspace=workspace,
        title=title,
        severity=severity,
        category=category,
        evidence=evidence,
        source_ids=source_ids or [],
        recommendation=recommendation,
    )


def export_report_csv(rows: list[dict[str, Any]]) -> bytes:
    """Export verified tabular rows to UTF-8 CSV bytes."""
    if not rows:
        return b""
    fieldnames = list(rows[0].keys())
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=fieldnames)
    writer.writeheader()
    for row in rows:
        writer.writerow(row)
    return buf.getvalue().encode("utf-8")


def export_report_markdown(
    title: str,
    metrics: list[Metric],
    risks: list[RiskContract],
    sections: list[tuple[str, str]] | None = None,
) -> str:
    """Render a clean Markdown report from verified metrics, risks, and sections."""
    lines = [f"# {title}", ""]
    if metrics:
        lines.append("## Key Metrics")
        for m in metrics:
            delta_str = f" ({m.delta})" if m.delta else ""
            lines.append(f"- **{m.label}**: {m.value}{delta_str}")
        lines.append("")

    if risks:
        lines.append("## Identified Risks")
        for r in risks:
            lines.append(f"- **[{r.severity.value.upper()}] {r.title}** — {r.evidence}")
            if r.recommendation:
                lines.append(f"  - *Recommendation:* {r.recommendation}")
        lines.append("")

    for heading, body in sections or []:
        lines.append(f"## {heading}")
        lines.append(body.strip())
        lines.append("")

    return "\n".join(lines).strip() + "\n"
