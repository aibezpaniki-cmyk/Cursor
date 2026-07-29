"""Collect stage — fetch RSS entries."""

from __future__ import annotations

from taipu.pipeline.base import PipelineContext, PipelineStage
from taipu.rss import RSSReader


class CollectStage(PipelineStage):
    """Load items from all configured RSS feeds."""

    name = "collect"

    def process(self, context: PipelineContext) -> PipelineContext:
        reader = RSSReader(context.rss_feeds)
        self.logger.info(
            "CollectStage: fetching %s feed(s)",
            len(context.rss_feeds),
        )
        entries = reader.fetch()
        context.entries = list(entries)
        context.stats["total"] = len(context.entries)
        self.logger.info("CollectStage: collected %s entries", len(context.entries))
        return context
