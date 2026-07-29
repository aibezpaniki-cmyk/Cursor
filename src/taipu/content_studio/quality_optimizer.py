"""Quality checks for adapted Content Studio versions."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import asdict, dataclass, field
from typing import Any

from taipu.logger import get_logger


@dataclass(slots=True)
class QualityScorecard:
    """Quality metrics for one adapted version."""

    readability: float
    uniqueness: float
    keyword_density: float
    cta_quality: float
    headline_quality: float
    overall: float
    issues: list[str] = field(default_factory=list)
    recommendations: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class QualityOptimizer:
    """Evaluate readability, uniqueness proxies, keyword density, CTA and headline."""

    def __init__(self) -> None:
        self.logger = get_logger()

    def evaluate(
        self,
        *,
        title: str,
        text: str,
        cta: str = "",
        keywords: Iterable[str] | None = None,
        source_text: str = "",
        headline_ctr: float = 0.0,
        cta_score: float = 0.0,
    ) -> QualityScorecard:
        body = (text or "").strip()
        title = (title or "").strip()
        issues: list[str] = []
        recommendations: list[str] = []

        readability = self._readability(body)
        uniqueness = self._uniqueness(body, source_text)
        density = self._keyword_density(body, keywords or [])
        headline_quality = float(headline_ctr) if headline_ctr else self._headline_fallback(title)
        cta_quality = float(cta_score) if cta_score else self._cta_fallback(cta)

        if readability < 55:
            issues.append("low readability")
            recommendations.append("Shorten sentences and simplify wording.")
        if uniqueness < 50:
            issues.append("low uniqueness vs source")
            recommendations.append("Rewrite more aggressively for the target platform.")
        if density > 6.0:
            issues.append("keyword stuffing risk")
            recommendations.append("Reduce repeated keywords.")
        elif density < 0.5 and list(keywords or []):
            issues.append("weak keyword presence")
            recommendations.append("Include primary keywords naturally once.")
        if headline_quality < 55:
            issues.append("weak headline")
            recommendations.append("Try a shorter headline with a concrete benefit.")
        if cta_quality < 55:
            issues.append("weak CTA")
            recommendations.append("Add a clear action verb to the CTA.")

        overall = round(
            (
                readability * 0.25
                + uniqueness * 0.2
                + max(0.0, 100.0 - abs(density - 2.0) * 10.0) * 0.15
                + headline_quality * 0.2
                + cta_quality * 0.2
            ),
            1,
        )
        overall = max(0.0, min(100.0, overall))

        scorecard = QualityScorecard(
            readability=round(readability, 1),
            uniqueness=round(uniqueness, 1),
            keyword_density=round(density, 2),
            cta_quality=round(cta_quality, 1),
            headline_quality=round(headline_quality, 1),
            overall=overall,
            issues=issues,
            recommendations=recommendations,
        )
        self.logger.info(
            "QualityOptimizer: overall=%.1f issues=%s",
            scorecard.overall,
            len(issues),
        )
        return scorecard

    def _readability(self, text: str) -> float:
        if not text:
            return 0.0
        sentences = [s for s in re.split(r"[.!?]+", text) if s.strip()]
        words = re.findall(r"\w+", text, flags=re.UNICODE)
        if not words:
            return 0.0
        avg_sentence = len(words) / max(1, len(sentences))
        avg_word = sum(len(w) for w in words) / len(words)
        score = 100.0
        # Penalize long sentences / long words.
        score -= max(0.0, (avg_sentence - 18) * 2.5)
        score -= max(0.0, (avg_word - 5.5) * 6.0)
        if len(text) < 80:
            score -= 10
        return max(0.0, min(100.0, score))

    def _uniqueness(self, text: str, source: str) -> float:
        if not text:
            return 0.0
        if not source:
            return 75.0
        a = set(re.findall(r"\w+", text.lower(), flags=re.UNICODE))
        b = set(re.findall(r"\w+", source.lower(), flags=re.UNICODE))
        if not a or not b:
            return 60.0
        overlap = len(a & b) / max(1, len(a | b))
        return max(0.0, min(100.0, round((1.0 - overlap) * 100.0, 1)))

    def _keyword_density(self, text: str, keywords: Iterable[str]) -> float:
        words = re.findall(r"\w+", (text or "").lower(), flags=re.UNICODE)
        if not words:
            return 0.0
        keys = [k.lower().strip() for k in keywords if str(k).strip()]
        if not keys:
            return 0.0
        hits = 0
        for word in words:
            if word in keys:
                hits += 1
        return round((hits / len(words)) * 100.0, 2)

    @staticmethod
    def _headline_fallback(title: str) -> float:
        length = len(title or "")
        if 35 <= length <= 70:
            return 70.0
        if 20 <= length <= 90:
            return 55.0
        return 40.0

    @staticmethod
    def _cta_fallback(cta: str) -> float:
        if not (cta or "").strip():
            return 30.0
        return 60.0
