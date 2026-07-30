"""Base types for the content pipeline."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from taipu.clients.telegram_client import TelegramPublisher
from taipu.database import Database
from taipu.logger import get_logger
from taipu.processor import Publication
from taipu.providers.provider_manager import ProviderManager
from taipu.quality.duplicate_detector import DuplicateDetector
from taipu.quality.quality_checker import QualityChecker, QualityReport
from taipu.rss import RSSEntry

if TYPE_CHECKING:
    from taipu.analytics.publication_history import PublicationHistory
    from taipu.analytics.topic_detector import TopicDetector
    from taipu.publishers.publisher_manager import PublisherManager


@dataclass
class PipelineContext:
    """Shared mutable state passed through pipeline stages."""

    database: Database
    publisher: TelegramPublisher
    provider_manager: ProviderManager
    quality_checker: QualityChecker
    duplicate_detector: DuplicateDetector
    publication_history: PublicationHistory | None = None
    topic_detector: TopicDetector | None = None
    publisher_manager: PublisherManager | None = None
    content_manager: Any | None = None
    rss_feeds: list[str] = field(default_factory=list)
    max_items_per_run: int = 10
    enable_rewrite: bool = True
    enable_title: bool = True
    enable_summary: bool = True
    enable_publish: bool = True
    minimum_quality_score: int = 70
    duplicate_threshold: float = 0.9
    forbidden_words: list[str] = field(default_factory=list)
    min_text_length: int = 150
    max_text_length: int = 4000

    entries: list[RSSEntry] = field(default_factory=list)
    entry: RSSEntry | None = None
    publication: Publication | None = None
    quality_report: QualityReport | None = None
    rejected: bool = False
    reject_reason: str = ""
    batch_urls: set[str] = field(default_factory=set)
    stats: dict[str, int] = field(
        default_factory=lambda: {
            "total": 0,
            "new": 0,
            "published": 0,
            "skipped": 0,
            "errors": 0,
            "rejected": 0,
        }
    )
    extras: dict[str, Any] = field(default_factory=dict)

    def reject(self, reason: str) -> None:
        """Mark the current item as rejected and stop later stages."""
        self.rejected = True
        self.reject_reason = reason


class PipelineStage(ABC):
    """
    Single pipeline step.

    Subclasses implement ``process``. ``run`` wraps logging for start,
    success, and failures.
    """

    name: str = "stage"

    def __init__(self) -> None:
        self.logger = get_logger()

    def is_enabled(self, context: PipelineContext) -> bool:
        """Return False to skip this stage for the current run/item."""
        return True

    def run(self, context: PipelineContext) -> PipelineContext:
        """Execute the stage with structured logging."""
        self.logger.info("Pipeline stage start: %s", self.name)
        try:
            if not self.is_enabled(context):
                self.logger.info("Pipeline stage skipped (disabled): %s", self.name)
                return context
            if context.rejected:
                self.logger.info(
                    "Pipeline stage skipped (rejected earlier): %s (%s)",
                    self.name,
                    context.reject_reason,
                )
                return context
            result = self.process(context)
            self.logger.info("Pipeline stage end: %s", self.name)
            return result
        except Exception as exc:  # noqa: BLE001
            self.logger.exception(
                "Pipeline stage error: %s (%s)",
                self.name,
                exc,
            )
            raise

    @abstractmethod
    def process(self, context: PipelineContext) -> PipelineContext:
        """Perform the stage work and return the updated context."""
        raise NotImplementedError
