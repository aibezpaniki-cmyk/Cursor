"""TitleAgent — AI headline generation."""

from __future__ import annotations

from dataclasses import replace

from taipu.agents.base import BaseAgent
from taipu.agents.context import AgentContext
from taipu.agents.results import AgentResult
from taipu.pipeline.title import normalize_title


class TitleAgent(BaseAgent):
    """Create a short title via ProviderManager + ``title`` prompt."""

    name = "TitleAgent"
    MAX_LEN = 70

    def validate(self, context: AgentContext) -> bool:
        if not super().validate(context):
            return False
        return bool(context.enable_title)

    def run(self, context: AgentContext) -> AgentResult:
        publication = context.publication
        assert publication is not None

        original_text = publication.text
        result = context.provider_manager.rewrite(publication, prompt="title")
        context.extras["ai_time_total"] = float(context.extras.get("ai_time_total", 0.0)) + float(
            context.provider_manager.last_duration or 0.0
        )
        if context.provider_manager.last_provider:
            context.extras["ai_provider"] = context.provider_manager.last_provider
            context.extras["ai_model"] = context.provider_manager.last_model

        generated = normalize_title(result.text or "", self.MAX_LEN)
        if not generated:
            context.publication = replace(result, text=original_text)
            return self._ok(
                message="empty AI title, kept original",
                data={"title": publication.title},
            )

        context.publication = replace(
            result,
            title=generated,
            text=original_text,
        )
        self.logger.info("TitleAgent: title=%r", generated)
        return self._ok(message="title created", data={"title": generated})
