"""Analytics package: AI memory, statistics, recommendations."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from analytics.publication_history import PublicationHistory
from analytics.recommendations import Recommendations
from analytics.statistics import AnalyticsSnapshot, Statistics
from analytics.style_analyzer import StyleAnalyzer
from analytics.topic_detector import TopicDetector
from logger import get_logger


class AnalyticsService:
    """Facade that updates history memory and analytics/report.json."""

    def __init__(
        self,
        db_path: str | Path,
        report_path: str | Path,
    ) -> None:
        self.logger = get_logger()
        self.history = PublicationHistory(db_path)
        self.report_path = Path(report_path)
        self.topic_detector = TopicDetector()
        self.style_analyzer = StyleAnalyzer()
        self.statistics = Statistics(
            history=self.history,
            topic_detector=self.topic_detector,
            style_analyzer=self.style_analyzer,
        )
        self.recommendations = Recommendations()

    def initialize(self) -> bool:
        """Initialize persistence used by analytics."""
        ok = self.history.initialize()
        self.report_path.parent.mkdir(parents=True, exist_ok=True)
        if not self.report_path.exists():
            self._write_report(
                {
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                    "publications": 0,
                    "skips": 0,
                    "duplicates": 0,
                    "avg_quality_score": 0,
                    "avg_rewrite_time": 0,
                    "provider_usage": {},
                    "topics": {},
                    "style": {},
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
        payload["updated_at"] = datetime.now(timezone.utc).isoformat()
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
