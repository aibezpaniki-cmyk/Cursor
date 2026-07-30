"""Collect stage — fetch RSS entries."""

from __future__ import annotations

from taipu.pipeline.base import PipelineContext, PipelineStage


class CollectStage(PipelineStage):
    """Load items from all configured RSS feeds."""

    name = "collect"

    def process(self, context: PipelineContext) -> PipelineContext:
        factory = context.extras.get("rss_reader_factory")
        if factory is None:
            raise RuntimeError(
                "CollectStage requires context.extras['rss_reader_factory']; "
                "wire Services.rss_extras() in production."
            )
        reader = factory()
        if reader.max_items_per_run != context.max_items_per_run:
            self.logger.warning(
                "CollectStage: reader max_items_per_run=%s differs from context=%s; "
                "using reader value",
                reader.max_items_per_run,
                context.max_items_per_run,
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
