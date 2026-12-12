"""Agent runtime with Strands Bedrock integration, hook tracing, and offline adapter."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from botocore.exceptions import BotoCoreError, ClientError, NoCredentialsError
from strands import Agent
from strands.hooks import AfterToolCallEvent, BeforeToolCallEvent, HookProvider, HookRegistry
from strands.models import BedrockModel

from starterkit.config import AppConfig
from starterkit.core.plugins import DomainPlugin, ServiceContext
from starterkit.db.repository import Repository
from starterkit.schemas.common import ToolStatus


def build_live_model(cfg: AppConfig) -> Any:
    """Instantiate BedrockModel when LLM_PROVIDER=bedrock, else Groq OpenAIModel."""
    if cfg.llm_provider == "bedrock":
        return BedrockModel(
            model_id=cfg.bedrock_model_id,
            region_name=cfg.aws_region,
        )
    if not cfg.groq_api_key:
        raise ValueError(
            "GROQ_API_KEY is not set in environment or .env. "
            f"Set GROQ_API_KEY to use Groq ({cfg.groq_model_id}), "
            "or set LLM_PROVIDER=bedrock."
        )
    from strands.models.openai import OpenAIModel

    return OpenAIModel(
        client_args={
            "api_key": cfg.groq_api_key,
            "base_url": cfg.groq_base_url,
        },
        model_id=cfg.groq_model_id,
    )

MAX_INPUT_CHARS = 8000
MAX_TOOL_CALLS_PER_TURN = 10


@dataclass
class RecordedTrace:
    tool_name: str
    status: ToolStatus
    duration_ms: float
    safe_summary: str


@dataclass
class AgentRunResult:
    reply: str
    mode: str  # "live" | "offline"
    traces: list[RecordedTrace] = field(default_factory=list)
    latency_ms: float = 0.0
    error: str | None = None


class ToolTraceHook(HookProvider):
    """Strands HookProvider that records real tool start/end/error events to SQLite."""

    def __init__(
        self,
        repo: Repository,
        domain: str,
        workspace: str,
        session_id: str,
        max_tool_calls: int = MAX_TOOL_CALLS_PER_TURN,
    ) -> None:
        self.repo = repo
        self.domain = domain
        self.workspace = workspace
        self.session_id = session_id
        self.max_tool_calls = max_tool_calls
        self._call_count = 0
        self._starts: dict[str, float] = {}
        self.traces: list[RecordedTrace] = []

    def register_hooks(self, registry: HookRegistry, **kwargs: Any) -> None:
        registry.add_callback(BeforeToolCallEvent, self.on_before_tool)
        registry.add_callback(AfterToolCallEvent, self.on_after_tool)

    def on_before_tool(self, event: BeforeToolCallEvent) -> None:
        tool_name = str(event.tool_use.get("name", "unknown_tool"))
        tool_use_id = str(event.tool_use.get("toolUseId", tool_name))
        self._call_count += 1
        if self._call_count > self.max_tool_calls:
            event.cancel_tool = f"Tool execution limit ({self.max_tool_calls}) reached."
            return

        self._starts[tool_use_id] = time.perf_counter()
        self.repo.add_tool_event(
            domain=self.domain,
            workspace=self.workspace,
            session_id=self.session_id,
            tool_name=tool_name,
            status=ToolStatus.STARTED,
            duration_ms=0.0,
            safe_summary=f"Invoking {tool_name}",
        )

    def on_after_tool(self, event: AfterToolCallEvent) -> None:
        tool_name = str(event.tool_use.get("name", "unknown_tool"))
        tool_use_id = str(event.tool_use.get("toolUseId", tool_name))
        t0 = self._starts.pop(tool_use_id, None)
        if event.duration is not None:
            duration_ms = round(float(event.duration) * 1000.0, 2)
        elif t0 is not None:
            duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        else:
            duration_ms = 0.0

        if event.exception is not None:
            status = ToolStatus.FAILED
            summary = f"{type(event.exception).__name__}: {str(event.exception)[:160]}"
        elif event.cancel_message:
            status = ToolStatus.FAILED
            summary = f"Cancelled: {event.cancel_message[:160]}"
        else:
            status = ToolStatus.SUCCEEDED
            summary = f"Completed {tool_name}"

        self.repo.add_tool_event(
            domain=self.domain,
            workspace=self.workspace,
            session_id=self.session_id,
            tool_name=tool_name,
            status=status,
            duration_ms=duration_ms,
            safe_summary=summary,
        )
        self.traces.append(
            RecordedTrace(
                tool_name=tool_name,
                status=status,
                duration_ms=duration_ms,
                safe_summary=summary,
            )
        )


def _extract_tool_callable(tool_obj: Any) -> tuple[str, Callable[..., Any] | None]:
    """Return (tool_name, callable) for a Strands @tool or plain function."""
    name = getattr(tool_obj, "tool_name", None) or getattr(tool_obj, "__name__", "unknown_tool")
    fn = getattr(tool_obj, "_tool_func", None) or (tool_obj if callable(tool_obj) else None)
    return str(name), fn


class FakeOfflineRuntime:
    """Deterministic offline runtime adapter for tests and demo mode without AWS."""

    def __init__(
        self,
        plugin: DomainPlugin,
        ctx: ServiceContext,
        tools: list[Any],
        custom_handler: Callable[[str, list[Any]], str] | None = None,
    ) -> None:
        self.plugin = plugin
        self.ctx = ctx
        self.tools = tools
        self.custom_handler = custom_handler

    def run(self, user_prompt: str) -> AgentRunResult:
        t0 = time.perf_counter()
        traces: list[RecordedTrace] = []
        assert self.ctx.repo is not None
        repo: Repository = self.ctx.repo

        if self.custom_handler is not None:
            try:
                reply = self.custom_handler(user_prompt, self.tools)
                elapsed = round((time.perf_counter() - t0) * 1000.0, 2)
                return AgentRunResult(
                    reply=f"[OFFLINE DEMO MODE]\n\n{reply}",
                    mode="offline",
                    traces=traces,
                    latency_ms=elapsed,
                )
            except Exception as exc:
                elapsed = round((time.perf_counter() - t0) * 1000.0, 2)
                err_msg = f"{type(exc).__name__}: {exc}"
                repo.add_tool_event(
                    self.ctx.domain,
                    self.ctx.workspace,
                    self.ctx.session_id,
                    "offline_handler",
                    ToolStatus.FAILED,
                    elapsed,
                    err_msg[:200],
                )
                return AgentRunResult(
                    reply=f"[OFFLINE DEMO MODE] Error: {err_msg}",
                    mode="offline",
                    traces=[
                        RecordedTrace("offline_handler", ToolStatus.FAILED, elapsed, err_msg[:200])
                    ],
                    latency_ms=elapsed,
                    error=err_msg,
                )

        # Default deterministic behavior: invoke zero-arg summary tools or list available tools
        tool_outputs: list[str] = []
        for tool_obj in self.tools[:3]:
            tool_name, fn = _extract_tool_callable(tool_obj)
            if fn is None:
                continue
            import inspect

            sig = inspect.signature(fn)
            required = [
                p
                for p in sig.parameters.values()
                if p.default is inspect.Parameter.empty
                and p.kind
                not in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD)
            ]
            if required:
                continue
            repo.add_tool_event(
                self.ctx.domain,
                self.ctx.workspace,
                self.ctx.session_id,
                tool_name,
                ToolStatus.STARTED,
                0.0,
                f"Invoking {tool_name}",
            )
            call_t0 = time.perf_counter()
            try:
                res = fn()
                call_ms = round((time.perf_counter() - call_t0) * 1000.0, 2)
                repo.add_tool_event(
                    self.ctx.domain,
                    self.ctx.workspace,
                    self.ctx.session_id,
                    tool_name,
                    ToolStatus.SUCCEEDED,
                    call_ms,
                    f"Completed {tool_name}",
                )
                traces.append(
                    RecordedTrace(
                        tool_name, ToolStatus.SUCCEEDED, call_ms, f"Completed {tool_name}"
                    )
                )
                tool_outputs.append(f"- **{tool_name}**: {res}")
            except Exception as exc:
                call_ms = round((time.perf_counter() - call_t0) * 1000.0, 2)
                summary = f"{type(exc).__name__}: {str(exc)[:160]}"
                repo.add_tool_event(
                    self.ctx.domain,
                    self.ctx.workspace,
                    self.ctx.session_id,
                    tool_name,
                    ToolStatus.FAILED,
                    call_ms,
                    summary,
                )
                traces.append(RecordedTrace(tool_name, ToolStatus.FAILED, call_ms, summary))
                return AgentRunResult(
                    reply=f"[OFFLINE DEMO MODE] Tool `{tool_name}` failed: {summary}",
                    mode="offline",
                    traces=traces,
                    latency_ms=round((time.perf_counter() - t0) * 1000.0, 2),
                    error=summary,
                )

        if tool_outputs:
            body = "\n".join(tool_outputs)
            reply = (
                f"[OFFLINE DEMO MODE — {self.plugin.name}]\n\n"
                f"Deterministic tool summary for: _{user_prompt[:120]}_\n\n{body}"
            )
        else:
            tool_names = [
                _extract_tool_callable(t)[0] for t in self.tools
            ] or ["(no domain tools registered yet)"]
            reply = (
                f"[OFFLINE DEMO MODE — {self.plugin.name}]\n\n"
                f"Received: _{user_prompt[:120]}_\n"
                f"Available domain tools: {', '.join(tool_names)}"
            )

        return AgentRunResult(
            reply=reply,
            mode="offline",
            traces=traces,
            latency_ms=round((time.perf_counter() - t0) * 1000.0, 2),
        )


class AgentRuntime:
    """Single-agent runtime per session/domain with persisted chat & tool traces."""

    def __init__(
        self,
        plugin: DomainPlugin,
        ctx: ServiceContext,
        offline_handler: Callable[[str, list[Any]], str] | None = None,
    ) -> None:
        self.plugin = plugin
        self.ctx = ctx
        self.offline_handler = offline_handler

    def run_turn(self, user_input: str) -> AgentRunResult:
        """Execute one chat turn, persisting user/assistant messages and tool traces."""
        assert self.ctx.repo is not None
        repo: Repository = self.ctx.repo

        cleaned = user_input.strip()
        if not cleaned:
            return AgentRunResult(
                reply="Please enter a non-empty prompt.",
                mode=self.ctx.config.agent_mode,
                error="Empty input",
            )
        if len(cleaned) > MAX_INPUT_CHARS:
            return AgentRunResult(
                reply=f"Input exceeds {MAX_INPUT_CHARS} character safety limit.",
                mode=self.ctx.config.agent_mode,
                error="Input too long",
            )

        repo.add_chat_message(
            self.ctx.domain, self.ctx.workspace, self.ctx.session_id, "user", cleaned
        )

        tools = self.plugin.tool_factory(self.ctx)

        if self.ctx.config.agent_mode == "offline":
            result = FakeOfflineRuntime(
                self.plugin, self.ctx, tools, custom_handler=self.offline_handler
            ).run(cleaned)
            repo.add_chat_message(
                self.ctx.domain,
                self.ctx.workspace,
                self.ctx.session_id,
                "assistant",
                result.reply,
            )
            return result

        # Live Amazon Bedrock + Strands execution (no silent mock fallback)
        t0 = time.perf_counter()
        hook = ToolTraceHook(
            repo=repo,
            domain=self.ctx.domain,
            workspace=self.ctx.workspace,
            session_id=self.ctx.session_id,
        )
        history = repo.list_chat_messages(
            self.ctx.domain, self.ctx.workspace, self.ctx.session_id, limit=10
        )
        context_lines = [
            f"{m.role.upper()}: {m.content}" for m in history[:-1]
        ]
        system_prompt = self.plugin.load_prompt()
        if context_lines:
            system_prompt = (
                f"{system_prompt}\n\nRecent conversation context:\n"
                + "\n".join(context_lines[-6:])
            )

        try:
            model = build_live_model(self.ctx.config)
            agent = Agent(
                model=model,
                tools=tools,
                system_prompt=system_prompt,
                hooks=[hook],
                callback_handler=None,
            )
            response = agent(cleaned)
            reply = str(response).strip()
            elapsed = round((time.perf_counter() - t0) * 1000.0, 2)
            repo.add_chat_message(
                self.ctx.domain, self.ctx.workspace, self.ctx.session_id, "assistant", reply
            )
            return AgentRunResult(
                reply=reply,
                mode="live",
                traces=hook.traces,
                latency_ms=elapsed,
            )
        except (NoCredentialsError, ClientError, BotoCoreError) as exc:
            elapsed = round((time.perf_counter() - t0) * 1000.0, 2)
            err_msg = f"AWS Bedrock error ({type(exc).__name__}): {exc}"
            repo.add_chat_message(
                self.ctx.domain,
                self.ctx.workspace,
                self.ctx.session_id,
                "assistant",
                f"Live agent error: {err_msg}",
            )
            return AgentRunResult(
                reply=f"Live agent error: {err_msg}",
                mode="live",
                traces=hook.traces,
                latency_ms=elapsed,
                error=err_msg,
            )
        except Exception as exc:
            elapsed = round((time.perf_counter() - t0) * 1000.0, 2)
            err_msg = f"{type(exc).__name__}: {exc}"
            repo.add_chat_message(
                self.ctx.domain,
                self.ctx.workspace,
                self.ctx.session_id,
                "assistant",
                f"Agent execution failed: {err_msg}",
            )
            return AgentRunResult(
                reply=f"Agent execution failed: {err_msg}",
                mode="live",
                traces=hook.traces,
                latency_ms=elapsed,
                error=err_msg,
            )
