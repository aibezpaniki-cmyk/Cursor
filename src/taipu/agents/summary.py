"""SummaryAgent — AI short description generation."""

from __future__ import annotations

from dataclasses import replace

from taipu.agents.base import BaseAgent
from taipu.agents.context import AgentContext
from taipu.agents.results import AgentResult
from taipu.pipeline.summary import normalize_summary


class SummaryAgent(BaseAgent):
    """Create a short summary via ProviderManager + ``summary`` prompt."""

    name = "SummaryAgent"
    MAX_LEN = 200

    def validate(self, context: AgentContext) -> bool:
        if not super().validate(context):
            return False
        return bool(context.enable_summary)

    def run(self, context: AgentContext) -> AgentResult:
        publication = context.publication
        assert publication is not None

        original_text = publication.text
        result = context.provider_manager.rewrite(publication, prompt="summary")
        context.extras["ai_time_total"] = float(context.extras.get("ai_time_total", 0.0)) + float(
            context.provider_manager.last_duration or 0.0
        )
        if context.provider_manager.last_provider:
            context.extras["ai_provider"] = context.provider_manager.last_provider
            context.extras["ai_model"] = context.provider_manager.last_model

        summary = normalize_summary(result.text or "", self.MAX_LEN)
        metadata = dict(result.metadata or {})
        if summary:
            metadata["summary"] = summary
            message = "summary created"
        else:
            message = "empty AI summary"

        context.publication = replace(
            result,
            text=original_text,
            metadata=metadata,
        )
        self.logger.info("SummaryAgent: %s (%s chars)", message, len(summary))
        return self._ok(message=message, data={"summary": summary})
