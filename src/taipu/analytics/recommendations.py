"""Generate actionable recommendations from analytics."""

from __future__ import annotations

from taipu.analytics.statistics import AnalyticsSnapshot
from taipu.logger import get_logger


class Recommendations:
    """Create human-readable recommendations from an analytics snapshot."""

    def __init__(
        self,
        *,
        long_text_threshold: float = 1200.0,
        duplicate_share_threshold: float = 0.3,
        provider_dominance_threshold: float = 0.8,
        low_quality_threshold: float = 75.0,
        slow_ai_threshold: float = 8.0,
    ) -> None:
        self.long_text_threshold = long_text_threshold
        self.duplicate_share_threshold = duplicate_share_threshold
        self.provider_dominance_threshold = provider_dominance_threshold
        self.low_quality_threshold = low_quality_threshold
        self.slow_ai_threshold = slow_ai_threshold
        self.logger = get_logger()

    def build(self, snapshot: AnalyticsSnapshot) -> list[str]:
        """Return recommendation messages for the current snapshot."""
        tips: list[str] = []

        avg_len = float(snapshot.style.get("avg_text_length", 0) or 0)
        if snapshot.publications and avg_len > self.long_text_threshold:
            tips.append(
                "Слишком длинные публикации: "
                f"средняя длина {avg_len:.0f} символов "
                f"(порог {self.long_text_threshold:.0f}). "
                "Сократите prompt rewrite или лимит Summary."
            )

        run_total = max(int(snapshot.run_stats.get("total", 0)), 1)
        duplicate_share = snapshot.duplicates / run_total
        if snapshot.duplicates and duplicate_share >= self.duplicate_share_threshold:
            tips.append(
                "Слишком много дублей: "
                f"{snapshot.duplicates} из {run_total} "
                f"({duplicate_share:.0%}). "
                "Проверьте источники RSS и duplicate_threshold."
            )

        usage = snapshot.provider_usage
        total_provider_calls = sum(usage.values())
        if total_provider_calls > 0:
            top_provider, top_count = max(usage.items(), key=lambda item: item[1])
            share = top_count / total_provider_calls
            if share >= self.provider_dominance_threshold and len(usage) == 1:
                tips.append(
                    "Слишком часто используется один AI-провайдер: "
                    f"{top_provider} ({share:.0%}). "
                    "Настройте fallback (Hydra / HuggingFace)."
                )

        if (
            snapshot.publications
            and snapshot.avg_quality_score
            and snapshot.avg_quality_score < self.low_quality_threshold
        ):
            tips.append(
                "Низкий quality score: "
                f"средний {snapshot.avg_quality_score} "
                f"(желательно ≥ {self.low_quality_threshold}). "
                "Усильте Normalize/Rewrite или порог minimum_quality_score."
            )

        if snapshot.avg_rewrite_time >= self.slow_ai_threshold:
            tips.append(
                "Длинное время ответа AI: "
                f"среднее {snapshot.avg_rewrite_time:.2f}с "
                f"(порог {self.slow_ai_threshold:.1f}с). "
                "Смените модель или уменьшите timeout/объём текста."
            )

        if not tips and snapshot.publications:
            tips.append("Показатели в норме. Можно расширять источники RSS.")

        self.logger.info("Recommendations: %s item(s)", len(tips))
        return tips
