"""Result and report dataclasses for the multi-agent system."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class AgentResult:
    """Outcome of a single agent execution."""

    agent_name: str
    success: bool
    data: dict[str, Any] = field(default_factory=dict)
    message: str = ""
    duration: float = 0.0
    error: str | None = None
    skipped: bool = False

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable representation."""
        return asdict(self)


@dataclass
class AgentReport:
    """Aggregated report for one or more agent chain runs."""

    results: list[AgentResult] = field(default_factory=list)
    started_at: str = ""
    finished_at: str = ""
    total_duration: float = 0.0
    items_processed: int = 0
    stats: dict[str, int] = field(default_factory=dict)

    @property
    def success_count(self) -> int:
        """Number of successful (non-skipped) agent results."""
        return sum(1 for item in self.results if item.success and not item.skipped)

    @property
    def failure_count(self) -> int:
        """Number of failed agent results."""
        return sum(1 for item in self.results if not item.success and not item.skipped)

    @property
    def skipped_count(self) -> int:
        """Number of skipped agent results."""
        return sum(1 for item in self.results if item.skipped)

    def add(self, result: AgentResult) -> None:
        """Append an agent result to the report."""
        self.results.append(result)

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable representation."""
        return {
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "total_duration": self.total_duration,
            "items_processed": self.items_processed,
            "success_count": self.success_count,
            "failure_count": self.failure_count,
            "skipped_count": self.skipped_count,
            "stats": dict(self.stats),
            "results": [item.to_dict() for item in self.results],
        }

    def summary(self) -> str:
        """Human-readable one-line summary."""
        return (
            f"AgentReport items={self.items_processed} "
            f"ok={self.success_count} fail={self.failure_count} "
            f"skip={self.skipped_count} duration={self.total_duration:.3f}s"
        )
