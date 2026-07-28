"""Aggregate publication and pipeline statistics."""

from __future__ import annotations

from collections import Counter
from dataclasses import asdict, dataclass, field
from statistics import mean
from typing import Any

from analytics.publication_history import HistoryRecord, PublicationHistory
from analytics.style_analyzer import StyleAnalyzer
from analytics.topic_detector import TopicDetector
from logger import get_logger


@dataclass(slots=True)
class AnalyticsSnapshot:
    """Full analytics snapshot for report.json and --stats."""

    publications: int = 0
    skips: int = 0
    duplicates: int = 0
    rejections: int = 0
    errors: int = 0
    success_rate: float = 0.0
    avg_quality_score: float = 0.0
    avg_rewrite_time: float = 0.0
    provider_usage: dict[str, int] = field(default_factory=dict)
    topics: dict[str, int] = field(default_factory=dict)
    style: dict[str, float | int] = field(default_factory=dict)
    memory: dict[str, Any] = field(default_factory=dict)
    recommendations: list[str] = field(default_factory=list)
    run_stats: dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class Statistics:
    """Compute analytics from publication history and latest run stats."""

    def __init__(
        self,
        history: PublicationHistory,
        topic_detector: TopicDetector | None = None,
        style_analyzer: StyleAnalyzer | None = None,
        memory_manager: Any | None = None,
    ) -> None:
        self.history = history
        self.topic_detector = topic_detector or TopicDetector()
        self.style_analyzer = style_analyzer or StyleAnalyzer()
        self.memory_manager = memory_manager
        self.logger = get_logger()

    def build(
        self,
        run_stats: dict[str, int] | None = None,
        recommendations: list[str] | None = None,
    ) -> AnalyticsSnapshot:
        """Build a complete analytics snapshot."""
        records = self.history.all_records(limit=5000)
        run = {
            "total": 0,
            "new": 0,
            "published": 0,
            "skipped": 0,
            "errors": 0,
            "rejected": 0,
        }
        if run_stats:
            run.update({key: int(value) for key, value in run_stats.items()})

        publications = len(records)
        quality_scores = [record.quality_score for record in records]
        rewrite_times = [record.rewrite_time for record in records if record.rewrite_time > 0]
        providers = Counter(
            (record.provider or "unknown") for record in records if record.provider
        )
        topics = Counter((record.topic or "Другое") for record in records)

        # Prefer cumulative counters from history + latest run skips/dupes.
        skips = int(run.get("skipped", 0))
        duplicates = self._count_duplicate_like(records, run)
        rejections = int(run.get("rejected", 0))
        errors = int(run.get("errors", 0))

        attempted = publications + skips + rejections + errors
        success_rate = (
            round((publications / attempted) * 100.0, 2) if attempted else 0.0
        )

        style_metrics = self.style_analyzer.analyze_texts(
            [record.content for record in records]
        )

        memory_section = self._memory_section(run)

        snapshot = AnalyticsSnapshot(
            publications=publications,
            skips=skips,
            duplicates=duplicates,
            rejections=rejections,
            errors=errors,
            success_rate=success_rate,
            avg_quality_score=(
                round(mean(quality_scores), 2) if quality_scores else 0.0
            ),
            avg_rewrite_time=(
                round(mean(rewrite_times), 3) if rewrite_times else 0.0
            ),
            provider_usage=dict(providers),
            topics=dict(topics),
            style=style_metrics.to_dict(),
            memory=memory_section,
            recommendations=list(recommendations or []),
            run_stats=run,
        )
        self.logger.info(
            "Statistics: publications=%s success_rate=%s%% avg_quality=%s memory=%s",
            snapshot.publications,
            snapshot.success_rate,
            snapshot.avg_quality_score,
            memory_section,
        )
        return snapshot

    def _memory_section(self, run: dict[str, int]) -> dict[str, Any]:
        """Build Analytics → Memory section."""
        section: dict[str, Any] = {
            "new_entities": 0,
            "new_facts": 0,
            "duplicates": int(run.get("skipped", 0)),
            "relations": 0,
            "knowledge_base_growth": {
                "entities": 0,
                "facts": 0,
                "relations": 0,
                "topics": 0,
                "publications": 0,
            },
        }
        manager = self.memory_manager
        if manager is None:
            return section
        try:
            stats = manager.stats()
        except Exception as exc:  # noqa: BLE001
            self.logger.warning("Statistics: memory stats failed (%s)", exc)
            return section
        section["relations"] = int(stats.get("relations", 0) or 0)
        section["knowledge_base_growth"] = {
            "entities": int(stats.get("entities", 0) or 0),
            "facts": int(stats.get("facts", 0) or 0),
            "relations": int(stats.get("relations", 0) or 0),
            "topics": int(stats.get("topics", 0) or 0),
            "publications": int(stats.get("publications", 0) or 0),
        }
        # Approximate "new" as current totals when no delta tracker is present.
        section["new_entities"] = int(stats.get("entities", 0) or 0)
        section["new_facts"] = int(stats.get("facts", 0) or 0)
        return section

    @staticmethod
    def _count_duplicate_like(
        records: list[HistoryRecord],
        run: dict[str, int],
    ) -> int:
        # History stores only published items; duplicates come from run stats.
        return int(run.get("skipped", 0))

    def log_summary(self, snapshot: AnalyticsSnapshot) -> None:
        """Write a human-readable analytics summary through the logger."""
        lines = [
            "========== ANALYTICS ==========",
            f"Публикаций:              {snapshot.publications}",
            f"Пропусков (run):         {snapshot.skips}",
            f"Дублей (run skipped):    {snapshot.duplicates}",
            f"Отклонено (run):         {snapshot.rejections}",
            f"Ошибок (run):            {snapshot.errors}",
            f"Успешность:              {snapshot.success_rate}%",
            f"Средний quality score:   {snapshot.avg_quality_score}",
            f"Среднее время AI (сек):  {snapshot.avg_rewrite_time}",
            f"Провайдеры:              {snapshot.provider_usage or '{}'}",
            f"Темы:                    {snapshot.topics or '{}'}",
            (
                "Стиль: avg_len="
                f"{snapshot.style.get('avg_text_length', 0)}, "
                f"sentence={snapshot.style.get('avg_sentence_length', 0)}, "
                f"emoji={snapshot.style.get('emoji_frequency', 0)}, "
                f"caps={snapshot.style.get('caps_frequency', 0)}, "
                f"links={snapshot.style.get('link_frequency', 0)}"
            ),
            f"Memory entities:         {snapshot.memory.get('knowledge_base_growth', {}).get('entities', 0)}",
            f"Memory facts:            {snapshot.memory.get('knowledge_base_growth', {}).get('facts', 0)}",
            f"Memory relations:        {snapshot.memory.get('relations', 0)}",
            f"Memory duplicates:       {snapshot.memory.get('duplicates', 0)}",
            "Рекомендации:",
        ]
        if snapshot.recommendations:
            lines.extend(f"  - {item}" for item in snapshot.recommendations)
        else:
            lines.append("  - замечаний нет")
        lines.append("===============================")
        for line in lines:
            self.logger.info("%s", line)
