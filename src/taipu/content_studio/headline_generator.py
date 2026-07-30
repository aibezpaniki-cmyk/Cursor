"""Headline generation with CTR scoring."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Any

from taipu.logger import get_logger


@dataclass(slots=True)
class HeadlineCandidate:
    """One headline variant with predicted CTR."""

    text: str
    ctr_score: float
    style: str
    reasons: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


_POWER = (
    "new",
    "guide",
    "how",
    "why",
    "top",
    "secret",
    "proven",
    "update",
    "launch",
    "новый",
    "как",
    "почему",
    "гид",
    "обзор",
)


class HeadlineGenerator:
    """Generate several headlines and estimate CTR probability."""

    def __init__(self) -> None:
        self.logger = get_logger()

    def generate(
        self,
        title: str,
        text: str,
        *,
        topic: str = "",
        limit: int = 5,
    ) -> list[HeadlineCandidate]:
        base = (title or "").strip() or self._first_sentence(text) or "Untitled"
        topic = (topic or "").strip()
        variants: list[tuple[str, str]] = [
            (base, "original"),
            (f"How {base}" if not base.lower().startswith("how") else base, "how_to"),
            (f"Why {base} matters now", "curiosity"),
            (f"{base}: key takeaways", "summary"),
            (f"Update: {base}", "news"),
        ]
        if topic:
            variants.append((f"{topic}: {base}", "topic"))

        # Russian-friendly alternatives when Cyrillic detected.
        if re.search(r"[а-яА-ЯёЁ]", base):
            variants.extend(
                [
                    (f"Как разобраться: {base}", "how_ru"),
                    (f"Коротко: {base}", "brief_ru"),
                    (f"Разбор: {base}", "analysis_ru"),
                ]
            )

        scored: list[HeadlineCandidate] = []
        seen: set[str] = set()
        for text_value, style in variants:
            cleaned = re.sub(r"\s+", " ", text_value).strip(" :")
            cleaned = cleaned[:120].rstrip()
            key = cleaned.casefold()
            if not cleaned or key in seen:
                continue
            seen.add(key)
            score, reasons = self.score_ctr(cleaned, topic=topic)
            scored.append(
                HeadlineCandidate(
                    text=cleaned,
                    ctr_score=score,
                    style=style,
                    reasons=reasons,
                )
            )

        scored.sort(key=lambda item: item.ctr_score, reverse=True)
        result = scored[: max(1, limit)]
        self.logger.info(
            "HeadlineGenerator: produced=%s best_ctr=%.1f",
            len(result),
            result[0].ctr_score if result else 0.0,
        )
        return result

    def score_ctr(self, headline: str, *, topic: str = "") -> tuple[float, list[str]]:
        """Heuristic CTR probability score in 0..100."""
        text = (headline or "").strip()
        score = 45.0
        reasons: list[str] = []
        length = len(text)
        if 35 <= length <= 70:
            score += 18
            reasons.append("optimal length")
        elif 20 <= length < 35 or 70 < length <= 90:
            score += 8
            reasons.append("acceptable length")
        else:
            score -= 8
            reasons.append("suboptimal length")

        lower = text.lower()
        if any(word in lower for word in _POWER):
            score += 12
            reasons.append("power words")
        if "?" in text:
            score += 6
            reasons.append("question hook")
        if re.search(r"\d", text):
            score += 7
            reasons.append("includes number")
        if topic and topic.lower() in lower:
            score += 5
            reasons.append("topic match")
        if text[:1].isupper():
            score += 3
        if text.isupper():
            score -= 15
            reasons.append("all caps penalty")

        score = max(0.0, min(100.0, round(score, 1)))
        return score, reasons

    @staticmethod
    def _first_sentence(text: str) -> str:
        chunk = (text or "").strip()
        if not chunk:
            return ""
        parts = re.split(r"(?<=[.!?])\s+", chunk)
        return (parts[0] if parts else chunk)[:120]
