"""Pipeline manager — run stages in order for each RSS item."""

from __future__ import annotations

from collections.abc import Iterable

from taipu.logger import get_logger
from taipu.pipeline.base import PipelineContext, PipelineStage
from taipu.pipeline.collect import CollectStage
from taipu.pipeline.normalize import NormalizeStage
from taipu.pipeline.publish import PublishStage
from taipu.pipeline.rewrite import RewriteStage
from taipu.pipeline.summary import SummaryStage
from taipu.pipeline.title import TitleStage
from taipu.pipeline.validation import ValidationStage
from taipu.shutdown import shutdown_is_requested


class PipelineManager:
    """
    Orchestrate the AI content pipeline.

    Flow:
    Collect → (per item) Normalize → Rewrite → Title → Summary →
    Validation → Publish
    """

    def __init__(
        self,
        context: PipelineContext,
        stages: Iterable[PipelineStage] | None = None,
    ) -> None:
        self.logger = get_logger()
        self.context = context
        self.collect_stage = CollectStage()
        self.item_stages: list[PipelineStage] = list(
            stages
            if stages is not None
            else (
                NormalizeStage(),
                RewriteStage(),
                TitleStage(),
                SummaryStage(),
                ValidationStage(),
                PublishStage(),
            )
        )

    def run(self) -> dict[str, int]:
        """Execute the full pipeline and return aggregated stats."""
        self.logger.info("PipelineManager: starting content pipeline")
        self.context.provider_manager.reset_run_budget()
        try:
            self.collect_stage.run(self.context)
        except Exception as exc:  # noqa: BLE001
            self.logger.exception("PipelineManager: collect failed: %s", exc)
            self.context.stats["errors"] += 1
            return dict(self.context.stats)

        if shutdown_is_requested():
            self.logger.info("PipelineManager: shutdown requested after collect; stopping")
            self._commit_feed_conditions()
            return dict(self.context.stats)

        for index, entry in enumerate(self.context.entries, start=1):
            self.logger.info(
                "PipelineManager: item %s/%s url=%s",
                index,
                len(self.context.entries),
                getattr(entry, "url", ""),
            )
            self.context.entry = entry
            self.context.publication = None
            self.context.quality_report = None
            self.context.rejected = False
            self.context.reject_reason = ""
            self.context.extras["ai_provider"] = ""
            self.context.extras["ai_model"] = ""
            self.context.extras["rewrite_time"] = 0.0
            self.context.extras["ai_time_total"] = 0.0

            try:
                for stage in self.item_stages:
                    self.context = stage.run(self.context)
                    if self.context.rejected:
                        self.logger.info(
                            "PipelineManager: stopping item early (%s)",
                            self.context.reject_reason,
                        )
                        break
            except Exception as exc:  # noqa: BLE001 — continue with next RSS item
                self.context.stats["errors"] += 1
                self.logger.exception(
                    "PipelineManager: item failed url=%s error=%s",
                    getattr(entry, "url", ""),
                    exc,
                )
                continue

            if shutdown_is_requested():
                self.logger.info(
                    "PipelineManager: shutdown requested after item %s/%s; stopping",
                    index,
                    len(self.context.entries),
                )
                break

        self.logger.info("PipelineManager: finished %s", self.context.stats)
        self._commit_feed_conditions()
        return dict(self.context.stats)

    def _commit_feed_conditions(self) -> None:
        """Persist ETag / Last-Modified only after a full processing pass."""
        reader = self.context.extras.get("rss_reader")
        if reader is None:
            return
        try:
            reader.commit_conditions()
        except Exception as exc:  # noqa: BLE001
            self.logger.exception(
                "PipelineManager: failed to commit feed conditions (%s)",
                exc,
            )
