"""Rewrite stage — AI rewrite via ProviderManager / PromptManager."""

from __future__ import annotations

from tap.pipeline.base import PipelineContext, PipelineStage


class RewriteStage(PipelineStage):
    """Rewrite publication text with the ``telegram`` prompt."""

    name = "rewrite"

    def is_enabled(self, context: PipelineContext) -> bool:
        return bool(context.enable_rewrite)

    def process(self, context: PipelineContext) -> PipelineContext:
        publication = context.publication
        if publication is None:
            raise RuntimeError("RewriteStage: publication is missing")

        self.logger.info("RewriteStage: rewriting %s", publication.url)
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
        context.extras["ai_time_total"] = float(context.extras.get("ai_time_total", 0.0)) + (
            float(manager.last_duration or 0.0)
        )

        self.logger.info(
            "RewriteStage: done %s provider=%s time=%.3fs",
            publication.url,
            manager.last_provider or "none",
            manager.last_duration,
        )
        return context
