"""Collect stage — fetch RSS entries."""

from __future__ import annotations

from pathlib import Path

from taipu.pipeline.base import PipelineContext, PipelineStage
from taipu.rss import FeedConditionStore, RSSReader


class CollectStage(PipelineStage):
    """Load items from all configured RSS feeds."""

    name = "collect"

    def process(self, context: PipelineContext) -> PipelineContext:
        factory = context.extras.get("rss_reader_factory")
        if factory is not None:
            reader = factory()
        else:
            store: FeedConditionStore | None = None
            cache_path = context.extras.get("feed_cache_path")
            if cache_path:
                store = FeedConditionStore(Path(str(cache_path)))

            reader = RSSReader(
                context.rss_feeds,
                timeout=float(context.extras.get("rss_timeout", 30) or 30),
                max_workers=int(context.extras.get("rss_max_workers", 5) or 5),
                max_items_per_run=int(context.max_items_per_run),
                condition_store=store,
            )
        self.logger.info(
            "CollectStage: fetching %s feed(s) max_items=%s",
            len(context.rss_feeds),
            reader.max_items_per_run,
        )
        entries = reader.fetch()
        context.entries = list(entries)
        context.stats["total"] = len(context.entries)
        # Defer ETag commit until PipelineManager finishes processing items.
        context.extras["rss_reader"] = reader
        context.extras["pending_feed_conditions"] = list(reader.pending_conditions)
        self.logger.info("CollectStage: collected %s entries", len(context.entries))
        return context
