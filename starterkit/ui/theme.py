"""Professional light-theme SaaS design system for LifeOps (static trusted CSS only)."""

from __future__ import annotations

import streamlit as st

_LIFEOPS_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

:root {
    --lo-bg: #F8FAFC;
    --lo-surface: #FFFFFF;
    --lo-border: #E2E8F0;
    --lo-border-strong: #CBD5E1;
    --lo-text: #0F172A;
    --lo-muted: #64748B;
    --lo-accent: #4F46E5;
    --lo-accent-hover: #4338CA;
    --lo-accent-soft: #EEF2FF;
    --lo-shadow: 0 1px 2px rgba(15, 23, 42, 0.04), 0 4px 12px rgba(15, 23, 42, 0.03);
}

html, body, [class*="css"] {
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
    color: var(--lo-text);
}

/* Canvas & remove Streamlit chrome */
.stApp {
    background-color: var(--lo-bg);
}

#MainMenu, footer, [data-testid="stDecoration"], [data-testid="stStatusWidget"] {
    visibility: hidden;
    display: none;
}

header[data-testid="stHeader"] {
    background: rgba(248, 250, 252, 0.85);
    backdrop-filter: blur(8px);
    border-bottom: 1px solid rgba(226, 232, 240, 0.6);
}

.block-container {
    padding-top: 2rem;
    padding-bottom: 3rem;
    max-width: 1280px;
}

/* Sidebar SaaS shell */
section[data-testid="stSidebar"] {
    background-color: var(--lo-surface) !important;
    border-right: 1px solid var(--lo-border);
    box-shadow: 1px 0 6px rgba(15, 23, 42, 0.02);
}

section[data-testid="stSidebar"] .block-container {
    padding-top: 1.5rem;
}

/* Sidebar nav links styled as clean pills */
[data-testid="stSidebarNav"] a {
    border-radius: 8px;
    padding: 0.48rem 0.75rem;
    margin: 2px 0;
    color: #334155 !important;
    font-weight: 500;
    transition: all 0.15s ease;
}

[data-testid="stSidebarNav"] a:hover {
    background-color: #F1F5F9;
    color: var(--lo-text) !important;
}

[data-testid="stSidebarNav"] a[aria-current="page"] {
    background-color: var(--lo-accent-soft) !important;
    color: var(--lo-accent) !important;
    font-weight: 600;
}

/* Headings */
h1, h2, h3 {
    color: var(--lo-text) !important;
    letter-spacing: -0.025em;
}

h1 {
    font-weight: 700 !important;
    font-size: 1.75rem !important;
}

h2 {
    font-weight: 600 !important;
    font-size: 1.25rem !important;
    margin-top: 0.75rem;
}

h3 {
    font-weight: 600 !important;
    font-size: 1.05rem !important;
}

/* KPI Metric Cards */
[data-testid="stMetric"] {
    background: var(--lo-surface);
    border: 1px solid var(--lo-border);
    border-radius: 12px;
    padding: 1rem 1.15rem;
    box-shadow: var(--lo-shadow);
    transition: border-color 0.15s ease, transform 0.15s ease;
}

[data-testid="stMetric"]:hover {
    border-color: var(--lo-border-strong);
    transform: translateY(-1px);
}

[data-testid="stMetricLabel"] {
    color: var(--lo-muted) !important;
    font-size: 0.78rem !important;
    font-weight: 600 !important;
    text-transform: uppercase;
    letter-spacing: 0.04em;
}

[data-testid="stMetricValue"] {
    color: var(--lo-text) !important;
    font-size: 1.6rem !important;
    font-weight: 700 !important;
    letter-spacing: -0.03em;
}

/* Buttons */
.stButton > button, .stDownloadButton > button {
    border-radius: 8px !important;
    font-weight: 500 !important;
    font-size: 0.875rem !important;
    padding: 0.5rem 1rem !important;
    border: 1px solid var(--lo-border) !important;
    background-color: var(--lo-surface) !important;
    color: var(--lo-text) !important;
    box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04) !important;
    transition: all 0.15s ease !important;
}

.stButton > button:hover, .stDownloadButton > button:hover {
    border-color: var(--lo-border-strong) !important;
    background-color: #F8FAFC !important;
}

.stButton > button[kind="primary"] {
    background-color: var(--lo-accent) !important;
    color: #FFFFFF !important;
    border-color: var(--lo-accent) !important;
    box-shadow: 0 1px 3px rgba(79, 70, 229, 0.25) !important;
}

.stButton > button[kind="primary"]:hover {
    background-color: var(--lo-accent-hover) !important;
    border-color: var(--lo-accent-hover) !important;
}

/* Inputs, selects, text areas */
input, textarea, [data-baseweb="select"] > div {
    border-radius: 8px !important;
    border-color: var(--lo-border) !important;
    background-color: var(--lo-surface) !important;
}

/* Containers, expanders, dataframes, chat messages */
[data-testid="stVerticalBlockBorderWrapper"] {
    background: var(--lo-surface);
    border: 1px solid var(--lo-border) !important;
    border-radius: 12px !important;
    padding: 0.25rem 0.5rem;
    box-shadow: var(--lo-shadow);
}

[data-testid="stExpander"] {
    background: var(--lo-surface);
    border: 1px solid var(--lo-border) !important;
    border-radius: 12px !important;
    box-shadow: var(--lo-shadow);
}

[data-testid="stDataFrame"] {
    background: var(--lo-surface);
    border: 1px solid var(--lo-border);
    border-radius: 12px;
    overflow: hidden;
    box-shadow: var(--lo-shadow);
}

[data-testid="stChatMessage"] {
    background: var(--lo-surface);
    border: 1px solid var(--lo-border);
    border-radius: 12px;
    padding: 0.9rem 1.1rem;
    margin-bottom: 0.65rem;
    box-shadow: var(--lo-shadow);
}

/* Plotly chart wrapper */
[data-testid="stPlotlyChart"] {
    background: var(--lo-surface);
    border: 1px solid var(--lo-border);
    border-radius: 12px;
    padding: 0.5rem;
    box-shadow: var(--lo-shadow);
}

/* Clean dividers */
hr {
    border-color: var(--lo-border) !important;
    margin: 1rem 0 !important;
}

/* Status callouts softer & cleaner */
[data-testid="stAlert"] {
    border-radius: 10px !important;
    border: 1px solid var(--lo-border) !important;
    box-shadow: none !important;
}

/* Brand block in sidebar */
.lo-brand {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 0.25rem 0 0.5rem 0;
}
.lo-brand-mark {
    width: 34px;
    height: 34px;
    border-radius: 9px;
    background: linear-gradient(135deg, #4F46E5 0%, #6366F1 100%);
    color: #FFFFFF;
    display: flex;
    align-items: center;
    justify-content: center;
    font-weight: 700;
    font-size: 1rem;
    box-shadow: 0 2px 6px rgba(79, 70, 229, 0.28);
}
.lo-brand-title {
    font-size: 1.15rem;
    font-weight: 700;
    color: #0F172A;
    line-height: 1.1;
}
.lo-brand-sub {
    font-size: 0.72rem;
    color: #64748B;
    font-weight: 500;
}

/* Executive page header */
.lo-page-eyebrow {
    font-size: 0.72rem;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    color: #4F46E5;
    margin-bottom: 0.15rem;
}
.lo-page-sub {
    color: #64748B;
    font-size: 0.92rem;
    margin-top: -0.5rem;
    margin-bottom: 1.25rem;
}
</style>
"""


def inject_lifeops_theme() -> None:
    """Inject static trusted LifeOps light-theme CSS."""
    st.markdown(_LIFEOPS_CSS, unsafe_allow_html=True)


def render_brand_mark() -> None:
    """Render static LifeOps logo header in the sidebar."""
    st.markdown(
        """
        <div class="lo-brand">
            <div class="lo-brand-mark">L</div>
            <div>
                <div class="lo-brand-title">LifeOps</div>
                <div class="lo-brand-sub">AI Productivity Workspace</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_page_header(eyebrow: str, title: str, subtitle: str) -> None:
    """Render clean static SaaS header block for a page."""
    st.markdown(f'<div class="lo-page-eyebrow">{eyebrow}</div>', unsafe_allow_html=True)
    st.title(title)
    st.markdown(f'<div class="lo-page-sub">{subtitle}</div>', unsafe_allow_html=True)
