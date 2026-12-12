"""Shared Streamlit UI widgets (KPIs, Plotly charts, risk cards) without unsafe HTML."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from starterkit.schemas.common import ChartSpec, Metric, RiskContract, RiskSeverity


def render_metrics_row(metrics: list[Metric]) -> None:
    """Render a responsive row of KPI metrics."""
    if not metrics:
        st.info("No metrics available yet. Load demo data or upload a document to begin.")
        return
    cols = st.columns(min(len(metrics), 4))
    for idx, m in enumerate(metrics):
        with cols[idx % len(cols)]:
            st.metric(label=m.label, value=m.value, delta=m.delta, help=m.help_text)


def render_chart_spec(spec: ChartSpec) -> None:
    """Render a typed ChartSpec using Plotly."""
    if not spec.data:
        st.info(f"No data available for chart: {spec.title}")
        return
    df = pd.DataFrame(spec.data)
    if spec.chart_type == "bar":
        fig = px.bar(df, x=spec.x, y=spec.y, color=spec.color, title=spec.title)
    elif spec.chart_type == "line":
        fig = px.line(df, x=spec.x, y=spec.y, color=spec.color, title=spec.title, markers=True)
    elif spec.chart_type == "area":
        fig = px.area(df, x=spec.x, y=spec.y, color=spec.color, title=spec.title)
    elif spec.chart_type == "scatter":
        fig = px.scatter(df, x=spec.x, y=spec.y, color=spec.color, title=spec.title)
    elif spec.chart_type == "pie":
        fig = px.pie(df, names=spec.x, values=spec.y, title=spec.title)
    else:
        st.warning(f"Unsupported chart type: {spec.chart_type}")
        return

    if spec.y_label:
        fig.update_yaxes(title_text=spec.y_label)
    if spec.chart_type == "bar" and not spec.color:
        fig.update_traces(marker_color="#4F46E5")
    fig.update_layout(
        template="plotly_white",
        font=dict(family="Inter, sans-serif", color="#0F172A", size=12),
        title_font=dict(size=14, color="#0F172A"),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=16, r=16, t=42, b=16),
        height=320,
        xaxis=dict(showgrid=False, linecolor="#E2E8F0"),
        yaxis=dict(gridcolor="#F1F5F9", zerolinecolor="#E2E8F0"),
    )
    st.plotly_chart(fig, use_container_width=True)


def render_risk_cards(risks: list[RiskContract]) -> None:
    """Render typed RiskContract cards using native Streamlit callouts."""
    if not risks:
        st.success("No active risks detected for the current verified records.")
        return
    for r in risks:
        header = f"[{r.severity.value.upper()}] {r.title}"
        body = f"{header}\n\nEvidence: {r.evidence}"
        if r.recommendation:
            body += f"\n\nRecommendation: {r.recommendation}"
        if r.severity in (RiskSeverity.CRITICAL, RiskSeverity.HIGH):
            st.error(body)
        elif r.severity == RiskSeverity.MEDIUM:
            st.warning(body)
        else:
            st.info(body)
