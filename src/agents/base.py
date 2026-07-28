"""Abstract base class for specialized AI agents."""

from __future__ import annotations

import time
from abc import ABC, abstractmethod
from typing import Any

from agents.context import AgentContext
from agents.results import AgentResult
from logger import get_agents_logger, get_logger


class BaseAgent(ABC):
    """
    Contract for every agent in the multi-agent chain.

    Subclasses implement ``run``. ``validate`` and ``report`` have
    sensible defaults and may be overridden.
    """

    name: str = "base"

    def __init__(self, name: str | None = None) -> None:
        self.name = name or self.__class__.__name__
        self.logger = get_logger()
        self.agents_logger = get_agents_logger()
        self._last_result: AgentResult | None = None

    def validate(self, context: AgentContext) -> bool:
        """
        Return True if this agent should run for the current context.

        Default: require a publication and respect soft abort for agents
        that opt into ``skip_on_abort``.
        """
        if context.publication is None:
            return False
        if context.abort_remaining and self.skip_on_abort:
            return False
        return True

    @property
    def skip_on_abort(self) -> bool:
        """If True, skip when a previous agent soft-aborted the item."""
        return True

    @abstractmethod
    def run(self, context: AgentContext) -> AgentResult:
        """Execute the agent and return a structured result."""
        raise NotImplementedError

    def report(self) -> AgentResult | None:
        """Return the last ``AgentResult`` produced by this instance."""
        return self._last_result

    def execute(self, context: AgentContext) -> AgentResult:
        """
        Validate, run, time, and log the agent.

        Exceptions are captured into a failed ``AgentResult`` so the
        manager can continue the chain.
        """
        started = time.perf_counter()
        self.agents_logger.info("Agent start: %s", self.name)

        if not self.validate(context):
            duration = time.perf_counter() - started
            result = AgentResult(
                agent_name=self.name,
                success=True,
                skipped=True,
                message=self._skip_message(context),
                duration=duration,
            )
            self._last_result = result
            self.agents_logger.info(
                "Agent skipped: %s (%.3fs) — %s",
                self.name,
                duration,
                result.message,
            )
            return result

        try:
            result = self.run(context)
            if result.duration <= 0:
                result.duration = time.perf_counter() - started
            self._last_result = result
            level = "info" if result.success else "warning"
            getattr(self.agents_logger, level)(
                "Agent end: %s success=%s duration=%.3fs message=%s",
                self.name,
                result.success,
                result.duration,
                result.message or result.error or "",
            )
            return result
        except Exception as exc:  # noqa: BLE001 — continue chain on agent errors
            duration = time.perf_counter() - started
            self.logger.exception("Agent error: %s (%s)", self.name, exc)
            result = AgentResult(
                agent_name=self.name,
                success=False,
                error=str(exc),
                message=f"exception: {exc}",
                duration=duration,
            )
            self._last_result = result
            self.agents_logger.error(
                "Agent failed: %s (%.3fs) error=%s",
                self.name,
                duration,
                exc,
            )
            return result

    def _skip_message(self, context: AgentContext) -> str:
        if context.publication is None:
            return "missing publication"
        if context.abort_remaining:
            return f"aborted earlier: {context.abort_reason or 'unknown'}"
        return "validation failed"

    def _ok(
        self,
        message: str = "",
        data: dict[str, Any] | None = None,
        duration: float = 0.0,
    ) -> AgentResult:
        return AgentResult(
            agent_name=self.name,
            success=True,
            message=message,
            data=data or {},
            duration=duration,
        )

    def _fail(
        self,
        message: str,
        data: dict[str, Any] | None = None,
        duration: float = 0.0,
        error: str | None = None,
    ) -> AgentResult:
        return AgentResult(
            agent_name=self.name,
            success=False,
            message=message,
            data=data or {},
            duration=duration,
            error=error or message,
        )
