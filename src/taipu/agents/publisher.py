"""PublisherAgent — publish via existing PublishStage."""

from __future__ import annotations

from taipu.agents.base import BaseAgent
from taipu.agents.context import AgentContext
from taipu.agents.results import AgentResult
from taipu.pipeline.base import PipelineContext
from taipu.pipeline.publish import PublishStage


class PublisherAgent(BaseAgent):
    """Delegate publishing to the existing ``PublishStage``."""

    name = "PublisherAgent"

    def __init__(self) -> None:
        super().__init__()
        self._stage = PublishStage()

    def validate(self, context: AgentContext) -> bool:
        if context.publication is None:
            return False
        if not context.enable_publish:
            return False
        return not context.abort_remaining

    def run(self, context: AgentContext) -> AgentResult:
        publication = context.publication
        assert publication is not None

        before = dict(context.stats)
        pipeline_context = to_pipeline_context(context)
        pipeline_context = self._stage.run(pipeline_context)
        sync_from_pipeline(context, pipeline_context)

        published = context.stats.get("published", 0) > before.get("published", 0)
        errors_grew = context.stats.get("errors", 0) > before.get("errors", 0)

        data = {
            "published": published,
            "rejected": pipeline_context.rejected,
            "reject_reason": pipeline_context.reject_reason,
            "url": publication.url,
        }

        if published:
            return self._ok(message="published", data=data)
        if pipeline_context.rejected:
            return self._ok(
                message=f"not published: {pipeline_context.reject_reason}",
                data=data,
            )
        if errors_grew:
            return self._fail(message="publish failed", data=data)
        return self._ok(message="publish completed without send", data=data)


def to_pipeline_context(context: AgentContext) -> PipelineContext:
    """Adapt ``AgentContext`` into a ``PipelineContext`` for PublishStage."""
    return PipelineContext(
        database=context.database,
        publisher=context.publisher,
        provider_manager=context.provider_manager,
        quality_checker=context.quality_checker,
        duplicate_detector=context.duplicate_detector,
        publication_history=context.publication_history,
        topic_detector=context.topic_detector,
        publisher_manager=context.publisher_manager,
        content_manager=context.content_manager,
        rss_feeds=list(context.rss_feeds),
        max_items_per_run=context.max_items_per_run,
        enable_rewrite=context.enable_rewrite,
        enable_title=context.enable_title,
        enable_summary=context.enable_summary,
        enable_publish=context.enable_publish,
        minimum_quality_score=context.minimum_quality_score,
        duplicate_threshold=context.duplicate_threshold,
        forbidden_words=list(context.forbidden_words),
        entry=context.entry,
        publication=context.publication,
        quality_report=context.quality_report,
        rejected=context.abort_remaining,
        reject_reason=context.abort_reason,
        batch_urls=context.batch_urls,
        stats=context.stats,
        extras=context.extras,
    )


def sync_from_pipeline(context: AgentContext, pipeline: PipelineContext) -> None:
    """Copy relevant PublishStage mutations back into AgentContext."""
    context.publication = pipeline.publication
    context.quality_report = pipeline.quality_report
    context.stats = pipeline.stats
    context.batch_urls = pipeline.batch_urls
    context.extras = pipeline.extras
    if pipeline.rejected:
        context.abort(pipeline.reject_reason or "publish rejected")
