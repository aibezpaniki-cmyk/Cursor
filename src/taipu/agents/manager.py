"""AgentManager — orchestrate specialized agents in a resilient chain."""

from __future__ import annotations

import time
from collections.abc import Iterable
from datetime import UTC, datetime

from taipu.agents.analytics import AnalyticsAgent
from taipu.agents.base import BaseAgent
from taipu.agents.context import AgentContext
from taipu.agents.memory import MemoryAgent
from taipu.agents.publisher import PublisherAgent
from taipu.agents.quality import QualityAgent
from taipu.agents.research import ResearchAgent
from taipu.agents.results import AgentReport, AgentResult
from taipu.agents.rewrite import RewriteAgent
from taipu.agents.seo import SEOAgent
from taipu.agents.summary import SummaryAgent
from taipu.agents.title import TitleAgent
from taipu.logger import get_agents_logger, get_logger
from taipu.pipeline.base import PipelineContext
from taipu.pipeline.collect import CollectStage
from taipu.pipeline.normalize import NormalizeStage
from taipu.shutdown import shutdown_is_requested


class AgentManager:
    """
    Run specialized agents in order, pass results forward, and aggregate
    an ``AgentReport``.

    A failure in one agent does not stop the remaining chain when the
    agent (or ``BaseAgent.execute``) recovers into an ``AgentResult``.
    Soft abort (e.g. quality rejection) skips publish but still allows
    AnalyticsAgent.
    """

    def __init__(
        self,
        context: AgentContext,
        agents: Iterable[BaseAgent] | None = None,
    ) -> None:
        self.logger = get_logger()
        self.agents_logger = get_agents_logger()
        self.context = context
        self.collect_stage = CollectStage()
        self.normalize_stage = NormalizeStage()
        self.agents: list[BaseAgent] = (
            list(agents)
            if agents is not None
            else self.default_agents(
                topic_detector=context.topic_detector,
                research_manager=context.research_manager,
                memory_manager=context.memory_manager,
            )
        )

    @staticmethod
    def default_agents(
        topic_detector=None,
        research_manager=None,
        memory_manager=None,
    ) -> list[BaseAgent]:
        """Build the standard processing chain."""
        return [
            ResearchAgent(
                topic_detector=topic_detector,
                research_manager=research_manager,
            ),
            MemoryAgent(memory_manager=memory_manager),
            RewriteAgent(),
            TitleAgent(),
            SummaryAgent(),
            SEOAgent(),
            QualityAgent(),
            PublisherAgent(),
            AnalyticsAgent(),
        ]

    def run(self) -> AgentReport:
        """Collect RSS, normalize each item, run the agent chain, return report."""
        started = time.perf_counter()
        started_at = datetime.now(UTC).isoformat()
        report = AgentReport(started_at=started_at)
        self.agents_logger.info("AgentManager: starting multi-agent run")
        self.logger.info("AgentManager: starting multi-agent run")
        self.context.provider_manager.reset_run_budget()

        try:
            pipeline_ctx = self._as_pipeline_context()
            self.collect_stage.run(pipeline_ctx)
            self.context.entries = list(pipeline_ctx.entries)
            self.context.stats = pipeline_ctx.stats
            self.context.extras = pipeline_ctx.extras
        except Exception as exc:  # noqa: BLE001
            self.logger.exception("AgentManager: collect failed: %s", exc)
            self.context.stats["errors"] += 1
            report.stats = dict(self.context.stats)
            report.finished_at = datetime.now(UTC).isoformat()
            report.total_duration = time.perf_counter() - started
            return report

        if shutdown_is_requested():
            self.logger.info("AgentManager: shutdown requested after collect; stopping")
            self._commit_feed_conditions()
            report.stats = dict(self.context.stats)
            report.finished_at = datetime.now(UTC).isoformat()
            report.total_duration = time.perf_counter() - started
            return report

        for index, entry in enumerate(self.context.entries, start=1):
            self.logger.info(
                "AgentManager: item %s/%s url=%s",
                index,
                len(self.context.entries),
                getattr(entry, "url", ""),
            )
            self.agents_logger.info(
                "AgentManager: item %s/%s url=%s",
                index,
                len(self.context.entries),
                getattr(entry, "url", ""),
            )
            self.context.entry = entry
            self.context.reset_item()

            try:
                pipeline_ctx = self._as_pipeline_context()
                pipeline_ctx = self.normalize_stage.run(pipeline_ctx)
                self._sync_from_pipeline(pipeline_ctx)
                if self.context.abort_remaining or self.context.publication is None:
                    self.context.stats["errors"] = self.context.stats.get("errors", 0) + (
                        0 if self.context.abort_remaining else 1
                    )
                    continue

                item_results = self.run_chain(self.context)
                for result in item_results:
                    report.add(result)
                report.items_processed += 1
            except Exception as exc:  # noqa: BLE001 — continue with next RSS item
                self.context.stats["errors"] += 1
                self.logger.exception(
                    "AgentManager: item failed url=%s error=%s",
                    getattr(entry, "url", ""),
                    exc,
                )
                report.add(
                    AgentResult(
                        agent_name="AgentManager",
                        success=False,
                        error=str(exc),
                        message=f"item failed: {exc}",
                    )
                )
                continue

            if shutdown_is_requested():
                self.logger.info(
                    "AgentManager: shutdown requested after item %s/%s; stopping",
                    index,
                    len(self.context.entries),
                )
                break

        if self.context.analytics is not None:
            try:
                self.context.analytics.update_report(run_stats=dict(self.context.stats))
            except Exception as exc:  # noqa: BLE001
                self.logger.exception("AgentManager: analytics update failed: %s", exc)
                self.context.stats["errors"] += 1

        self._commit_feed_conditions()

        report.stats = dict(self.context.stats)
        report.finished_at = datetime.now(UTC).isoformat()
        report.total_duration = time.perf_counter() - started
        self.agents_logger.info("AgentManager: finished %s", report.summary())
        self.logger.info("AgentManager: finished %s", report.summary())
        return report

    def _commit_feed_conditions(self) -> None:
        reader = self.context.extras.get("rss_reader")
        if reader is None:
            return
        try:
            reader.commit_conditions()
        except Exception as exc:  # noqa: BLE001
            self.logger.exception(
                "AgentManager: failed to commit feed conditions (%s)",
                exc,
            )

    def run_chain(self, context: AgentContext) -> list[AgentResult]:
        """
        Execute agents sequentially for one publication.

        Each result is stored on the context and passed forward via
        ``context.last_result`` / ``context.chain_results``.
        """
        results: list[AgentResult] = []
        for agent in self.agents:
            result = agent.execute(context)
            context.last_result = result
            context.chain_results.append(result)
            results.append(result)
            self.agents_logger.info(
                "AgentManager: timed %s=%.3fs success=%s skipped=%s",
                agent.name,
                result.duration,
                result.success,
                result.skipped,
            )
            if not result.success:
                context.stats["errors"] = context.stats.get("errors", 0) + 1
                # Continue — do not abort the whole chain on a single failure
        return results

    def _as_pipeline_context(self) -> PipelineContext:
        return PipelineContext(
            database=self.context.database,
            publisher=self.context.publisher,
            provider_manager=self.context.provider_manager,
            quality_checker=self.context.quality_checker,
            duplicate_detector=self.context.duplicate_detector,
            publication_history=self.context.publication_history,
            topic_detector=self.context.topic_detector,
            publisher_manager=self.context.publisher_manager,
            content_manager=self.context.content_manager,
            rss_feeds=list(self.context.rss_feeds),
            max_items_per_run=self.context.max_items_per_run,
            enable_rewrite=self.context.enable_rewrite,
            enable_title=self.context.enable_title,
            enable_summary=self.context.enable_summary,
            enable_publish=self.context.enable_publish,
            minimum_quality_score=self.context.minimum_quality_score,
            duplicate_threshold=self.context.duplicate_threshold,
            forbidden_words=list(self.context.forbidden_words),
            entries=list(self.context.entries),
            entry=self.context.entry,
            publication=self.context.publication,
            quality_report=self.context.quality_report,
            rejected=self.context.abort_remaining,
            reject_reason=self.context.abort_reason,
            batch_urls=self.context.batch_urls,
            stats=self.context.stats,
            extras=self.context.extras,
        )

    def _sync_from_pipeline(self, pipeline: PipelineContext) -> None:
        self.context.entries = list(pipeline.entries)
        self.context.entry = pipeline.entry
        self.context.publication = pipeline.publication
        self.context.quality_report = pipeline.quality_report
        self.context.stats = pipeline.stats
        self.context.batch_urls = pipeline.batch_urls
        self.context.extras = pipeline.extras
        if pipeline.rejected:
            self.context.abort(pipeline.reject_reason or "normalize rejected")
