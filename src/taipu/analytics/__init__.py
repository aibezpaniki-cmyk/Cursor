"""Analytics package: AI memory, statistics, recommendations."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from taipu.analytics.publication_history import PublicationHistory
from taipu.analytics.recommendations import Recommendations
from taipu.analytics.statistics import AnalyticsSnapshot, Statistics
from taipu.analytics.style_analyzer import StyleAnalyzer
from taipu.analytics.topic_detector import TopicDetector
from taipu.logger import get_logger

if TYPE_CHECKING:
    from taipu.content_studio import ContentManager
    from taipu.memory.memory_manager import MemoryManager
    from taipu.publishers.publisher_manager import PublisherManager


class AnalyticsService:
    """Facade that updates history memory and analytics/report.json."""

    def __init__(
        self,
        db_path: str | Path,
        report_path: str | Path,
        memory_db_path: str | Path | None = None,
        queue_db_path: str | Path | None = None,
    ) -> None:
        self.logger = get_logger()
        self.history = PublicationHistory(db_path)
        self.report_path = Path(report_path)
        self.memory_db_path = Path(memory_db_path) if memory_db_path else None
        self.queue_db_path = Path(queue_db_path) if queue_db_path else None
        self.topic_detector = TopicDetector()
        self.style_analyzer = StyleAnalyzer()
        self.statistics = Statistics(
            history=self.history,
            topic_detector=self.topic_detector,
            style_analyzer=self.style_analyzer,
        )
        self.recommendations = Recommendations()
        self.memory_manager: MemoryManager | None = None
        self.publisher_manager: PublisherManager | None = None
        self.content_manager: ContentManager | None = None

    def attach_memory(self, memory_manager: MemoryManager) -> None:
        """Attach an initialized MemoryManager for Memory analytics section."""
        self.memory_manager = memory_manager
        self.statistics.memory_manager = memory_manager

    def attach_publishers(self, publisher_manager: PublisherManager) -> None:
        """Attach PublisherManager for Platforms analytics section."""
        self.publisher_manager = publisher_manager
        self.statistics.publisher_manager = publisher_manager

    def attach_content_studio(self, content_manager: ContentManager) -> None:
        """Attach ContentManager for Content Studio analytics section."""
        self.content_manager = content_manager
        self.statistics.content_manager = content_manager

    def initialize(self) -> bool:
        """Initialize persistence used by analytics."""
        ok = self.history.initialize()
        if self.memory_manager is None and self.memory_db_path is not None:
            try:
                from taipu.memory import MemoryManager

                manager = MemoryManager(db_path=self.memory_db_path)
                if manager.initialize():
                    self.attach_memory(manager)
            except Exception as exc:  # noqa: BLE001
                self.logger.warning("Analytics: memory attach skipped (%s)", exc)
        if self.publisher_manager is None and self.queue_db_path is not None:
            try:
                from taipu.publishers import PublisherManager

                manager = PublisherManager(queue_db_path=self.queue_db_path)
                if manager.initialize():
                    self.attach_publishers(manager)
            except Exception as exc:  # noqa: BLE001
                self.logger.warning("Analytics: publishers attach skipped (%s)", exc)
        if self.content_manager is None:
            try:
                from taipu.content_studio import ContentManager

                self.attach_content_studio(ContentManager(enabled=True))
            except Exception as exc:  # noqa: BLE001
                self.logger.warning("Analytics: content studio attach skipped (%s)", exc)
        self.report_path.parent.mkdir(parents=True, exist_ok=True)
        if not self.report_path.exists():
            self._write_report(
                {
                    "updated_at": datetime.now(UTC).isoformat(),
                    "publications": 0,
                    "skips": 0,
                    "duplicates": 0,
                    "avg_quality_score": 0,
                    "avg_rewrite_time": 0,
                    "provider_usage": {},
                    "topics": {},
                    "style": {},
                    "memory": {},
                    "platforms": {},
                    "content_studio": {},
                    "recommendations": [],
                    "run_stats": {},
                }
            )
        return ok

    def update_report(self, run_stats: dict[str, int] | None = None) -> AnalyticsSnapshot:
        """Recompute analytics and rewrite ``analytics/report.json``."""
        snapshot = self.statistics.build(run_stats=run_stats)
        tips = self.recommendations.build(snapshot)
        snapshot.recommendations = tips
        payload = snapshot.to_dict()
        payload["updated_at"] = datetime.now(UTC).isoformat()
        self._write_report(payload)
        return snapshot

    def _write_report(self, payload: dict[str, Any]) -> None:
        try:
            self.report_path.parent.mkdir(parents=True, exist_ok=True)
            self.report_path.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            self.logger.info("Analytics report updated: %s", self.report_path)
        except OSError as exc:
            self.logger.error("Failed to write analytics report: %s", exc)


__all__ = [
    "AnalyticsService",
    "AnalyticsSnapshot",
    "PublicationHistory",
    "Recommendations",
    "Statistics",
    "StyleAnalyzer",
    "TopicDetector",
]
