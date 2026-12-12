"""Productivity plugin registration."""

from __future__ import annotations

from pathlib import Path

from starterkit.core.plugins import DomainPlugin
from starterkit.domains.productivity.dashboard import render_productivity_dashboard
from starterkit.domains.productivity.rules import analyze_productivity_risks, seed_productivity_demo
from starterkit.domains.productivity.schemas import RawCommitmentInput
from starterkit.domains.productivity.tools import build_productivity_tools

PLUGIN = DomainPlugin(
    id="productivity",
    name="LifeOps",
    tagline="Task extraction, conflict detection, and constraint scheduling",
    prompt_path=Path(__file__).with_name("prompt.md"),
    tool_factory=build_productivity_tools,
    ingestion_schemas={"commitments": RawCommitmentInput},
    risk_analyzer=analyze_productivity_risks,
    dashboard_renderer=render_productivity_dashboard,
    demo_loader=seed_productivity_demo,
    suggested_prompts=[
        "Detect schedule conflicts and optimize my daily plan.",
        "I have an urgent 2-hour meeting at 2 PM — replan my remaining tasks.",
    ],
)
