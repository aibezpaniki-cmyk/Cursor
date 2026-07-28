"""Rewrite stage — AI rewrite via ProviderManager / PromptManager."""

from __future__ import annotations

from pipeline.base import PipelineContext, PipelineStage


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
        self.logger.info("RewriteStage: done %s", publication.url)
        return context
