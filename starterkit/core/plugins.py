"""Explicit domain plugin contract and registry (zero domain rules in core)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from starterkit.config import AppConfig
from starterkit.schemas.common import RiskContract


class UnknownDomainError(KeyError):
    """Raised when an unregistered domain ID is requested."""

    def __init__(self, domain_id: str, available: list[str]) -> None:
        self.domain_id = domain_id
        self.available = available
        super().__init__(
            f"Unknown domain '{domain_id}'. Available domains: {', '.join(available)}."
        )


@dataclass
class ServiceContext:
    """Session-scoped context injected into plugin tools, rules, and UI renderers."""

    config: AppConfig
    domain: str
    workspace: str
    session_id: str
    repo: Any = None
    storage: Any = None
    approval_service: Any = None
    scheduler: Any = None
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class DomainPlugin:
    """Contract implemented by every interchangeable domain plugin."""

    id: str
    name: str
    tagline: str
    prompt_path: Path
    tool_factory: Callable[[ServiceContext], list[Any]]
    ingestion_schemas: dict[str, type[BaseModel]]
    risk_analyzer: Callable[[ServiceContext], list[RiskContract]]
    dashboard_renderer: Callable[[ServiceContext], None]
    demo_loader: Callable[[ServiceContext], dict[str, Any]]
    suggested_prompts: list[str] = field(default_factory=list)

    def load_prompt(self) -> str:
        """Read the plugin's system prompt markdown."""
        return self.prompt_path.read_text(encoding="utf-8").strip()


class PluginRegistry:
    """Explicit registry of available domain plugins."""

    def __init__(self, plugins: list[DomainPlugin] | None = None) -> None:
        self._plugins: dict[str, DomainPlugin] = {}
        if plugins:
            for plugin in plugins:
                self.register(plugin)

    def register(self, plugin: DomainPlugin) -> None:
        if plugin.id in self._plugins:
            raise ValueError(f"Duplicate plugin id: '{plugin.id}'")
        self._plugins[plugin.id] = plugin

    def get(self, domain_id: str) -> DomainPlugin:
        key = domain_id.strip().lower()
        if key not in self._plugins:
            raise UnknownDomainError(domain_id, self.list_ids())
        return self._plugins[key]

    def list_ids(self) -> list[str]:
        return list(self._plugins.keys())

    def list_plugins(self) -> list[DomainPlugin]:
        return list(self._plugins.values())


def build_default_registry() -> PluginRegistry:
    """Build the explicit registry containing the LifeOps productivity plugin."""
    from starterkit.domains.productivity.plugin import PLUGIN as PRODUCTIVITY_PLUGIN

    return PluginRegistry([PRODUCTIVITY_PLUGIN])
