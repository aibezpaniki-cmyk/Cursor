"""RewriteAgent — AI rewrite via ProviderManager / PromptManager."""

from __future__ import annotations

from agents.base import BaseAgent
from agents.context import AgentContext
from agents.results import AgentResult


class RewriteAgent(BaseAgent):
    """Rewrite publication text using the ``telegram`` prompt template."""

    name = "RewriteAgent"

    def validate(self, context: AgentContext) -> bool:
        if not super().validate(context):
            return False
        return bool(context.enable_rewrite)

    def run(self, context: AgentContext) -> AgentResult:
        publication = context.publication
        assert publication is not None

        updated = context.provider_manager.rewrite(publication, prompt="telegram")
        context.publication = updated

        manager = context.provider_manager
        context.extras["ai_provider"] = manager.last_provider or context.extras.get(
            "ai_provider", ""
        )
        context.extras["ai_model"] = manager.last_model or context.extras.get(
            "ai_model", ""
        )
        context.extras["rewrite_time"] = float(manager.last_duration or 0.0)
        context.extras["ai_time_total"] = float(
            context.extras.get("ai_time_total", 0.0)
        ) + float(manager.last_duration or 0.0)

        data = {
            "provider": manager.last_provider or "",
            "model": manager.last_model or "",
            "duration": float(manager.last_duration or 0.0),
            "text_length": len(updated.text or ""),
        }
        self.logger.info(
            "RewriteAgent: done url=%s provider=%s",
            publication.url,
            data["provider"] or "none",
        )
        return self._ok(message="rewrite complete", data=data)
