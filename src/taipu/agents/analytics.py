"""AnalyticsAgent — record per-item and run statistics."""

from __future__ import annotations

from taipu.agents.base import BaseAgent
from taipu.agents.context import AgentContext
from taipu.agents.results import AgentResult


class AnalyticsAgent(BaseAgent):
    """
    Record statistics for the current item.

    Does not soft-abort: analytics should run even when earlier agents
    failed or skipped publish, whenever a publication exists.
    """

    name = "AnalyticsAgent"

    @property
    def skip_on_abort(self) -> bool:
        return False

    def validate(self, context: AgentContext) -> bool:
        return context.publication is not None

    def run(self, context: AgentContext) -> AgentResult:
        publication = context.publication
        assert publication is not None

        chain = [
            {
                "agent": item.agent_name,
                "success": item.success,
                "skipped": item.skipped,
                "duration": item.duration,
                "message": item.message,
            }
            for item in context.chain_results
        ]
        total_chain = sum(float(item.duration or 0.0) for item in context.chain_results)

        quality_score = None
        if context.quality_report is not None:
            quality_score = float(context.quality_report.score)

        data = {
            "url": publication.url,
            "title": publication.title,
            "topic": context.research.get("topic", ""),
            "language": context.research.get("language", ""),
            "slug": context.seo.get("slug", ""),
            "quality_score": quality_score,
            "ai_provider": context.extras.get("ai_provider", ""),
            "ai_model": context.extras.get("ai_model", ""),
            "rewrite_time": float(context.extras.get("rewrite_time", 0.0) or 0.0),
            "chain_duration": total_chain,
            "abort_reason": context.abort_reason,
            "chain": chain,
        }

        buffer = context.extras.setdefault("analytics_items", [])
        if isinstance(buffer, list):
            buffer.append(data)

        self.agents_logger.info(
            "AnalyticsAgent: url=%s topic=%s quality=%s provider=%s chain=%.3fs",
            publication.url,
            data["topic"],
            quality_score,
            data["ai_provider"] or "none",
            total_chain,
        )
        self.logger.info(
            "AnalyticsAgent: recorded stats for %s",
            publication.url,
        )
        return self._ok(message="stats recorded", data=data)
