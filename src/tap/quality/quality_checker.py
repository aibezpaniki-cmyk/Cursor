"""Publication quality checks and scoring."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any

from tap.logger import get_logger
from tap.quality.duplicate_detector import DuplicateDetector
from tap.quality.similarity import uniqueness_percent

_HTML_RE = re.compile(r"<[^>]+>")
_URL_RE = re.compile(r"https?://\S+|www\.\S+", re.IGNORECASE)
_MD_RE = re.compile(
    r"(^|\s)(#{1,6}\s|\*\*[^*]+\*\*|__[^_]+__|`{1,3}[^`]+`{1,3}|\[[^\]]+\]\([^)]+\))",
    re.MULTILINE,
)
_EMOJI_RE = re.compile(
    "["
    "\U0001F300-\U0001FAFF"
    "\U00002700-\U000027BF"
    "\U0001F1E0-\U0001F1FF"
    "]+",
    flags=re.UNICODE,
)
_SENTENCE_RE = re.compile(r"(?<=[.!?…])\s+")


@dataclass(slots=True)
class QualityReport:
    """Structured quality / duplicate assessment for one publication."""

    valid: bool
    score: int
    duplicates: bool
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    uniqueness: float = 100.0
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable representation."""
        return asdict(self)


class QualityChecker:
    """
    Evaluate publication text quality and duplicates.

    Hard failures go to ``errors`` and force ``valid=False``.
    Soft issues go to ``warnings`` and reduce ``score``.
    """

    MIN_LEN = 150
    MAX_LEN = 4000
    MAX_EMOJI = 8
    MAX_EMOJI_RATIO = 0.08
    MAX_UPPER_RATIO = 0.45

    def __init__(
        self,
        duplicate_detector: DuplicateDetector,
        minimum_quality_score: int = 70,
        forbidden_words: list[str] | None = None,
    ) -> None:
        self.duplicate_detector = duplicate_detector
        self.minimum_quality_score = int(minimum_quality_score)
        self.forbidden_words = [
            str(word).strip().lower()
            for word in (forbidden_words or [])
            if str(word).strip()
        ]
        self.logger = get_logger()

    def check(self, title: str, text: str, source: str = "") -> QualityReport:
        """Run all quality and duplicate checks."""
        errors: list[str] = []
        warnings: list[str] = []
        score = 100
        body = (text or "").strip()
        headline = (title or "").strip()

        if not body:
            errors.append("empty text")
            score -= 40
        else:
            if len(body) < self.MIN_LEN:
                errors.append(f"text too short ({len(body)} < {self.MIN_LEN})")
                score -= 25
            if len(body) > self.MAX_LEN:
                errors.append(f"text too long ({len(body)} > {self.MAX_LEN})")
                score -= 25

            sentences = [s.strip() for s in _SENTENCE_RE.split(body) if s.strip()]
            if self._repeated_blocks(sentences):
                errors.append("repeated sentences detected")
                score -= 15

            paragraphs = [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()]
            if self._repeated_blocks(paragraphs):
                errors.append("repeated paragraphs detected")
                score -= 15

            emoji_count = len(_EMOJI_RE.findall(body))
            emoji_ratio = emoji_count / max(len(body), 1)
            if emoji_count > self.MAX_EMOJI or emoji_ratio > self.MAX_EMOJI_RATIO:
                warnings.append(
                    f"too many emoji (count={emoji_count}, ratio={emoji_ratio:.2%})"
                )
                score -= 10

            letters = [ch for ch in body if ch.isalpha()]
            if letters:
                upper_ratio = sum(1 for ch in letters if ch.isupper()) / len(letters)
                if upper_ratio > self.MAX_UPPER_RATIO:
                    warnings.append(
                        f"too many uppercase letters ({upper_ratio:.0%})"
                    )
                    score -= 10

            urls = _URL_RE.findall(body)
            if urls:
                warnings.append(f"url present in text ({len(urls)})")
                score -= 5

            if _HTML_RE.search(body):
                errors.append("html tags present")
                score -= 20

            if _MD_RE.search(body):
                warnings.append("markdown markup present")
                score -= 5

            lowered = body.lower()
            hit_words = [word for word in self.forbidden_words if word in lowered]
            if hit_words:
                errors.append(
                    f"forbidden words: {', '.join(sorted(set(hit_words)))}"
                )
                score -= 30

        duplicates, dup_reason = self.duplicate_detector.check_duplicate(
            title=headline,
            content=body,
        )
        if duplicates:
            errors.append(f"duplicate detected: {dup_reason}")
            score -= 40

        corpus = self.duplicate_detector.recent_contents(limit=100)
        uniqueness = uniqueness_percent(body, corpus) if body else 0.0
        if uniqueness < 20:
            warnings.append(f"low uniqueness ({uniqueness}%)")
            score -= 15
        elif uniqueness < 40:
            warnings.append(f"moderate uniqueness ({uniqueness}%)")
            score -= 8

        score = max(0, min(100, int(score)))
        if score < self.minimum_quality_score:
            errors.append(
                f"quality score below minimum "
                f"({score} < {self.minimum_quality_score})"
            )

        valid = (not errors) and (not duplicates) and (
            score >= self.minimum_quality_score
        )

        report = QualityReport(
            valid=valid,
            score=score,
            duplicates=bool(duplicates),
            warnings=warnings,
            errors=errors,
            uniqueness=uniqueness,
            details={
                "title": headline,
                "source": source,
                "length": len(body),
                "duplicate_reason": dup_reason,
            },
        )
        self.logger.info(
            "QualityChecker: valid=%s score=%s duplicates=%s errors=%s warnings=%s",
            report.valid,
            report.score,
            report.duplicates,
            len(report.errors),
            len(report.warnings),
        )
        return report

    @staticmethod
    def _repeated_blocks(blocks: list[str]) -> bool:
        normalized = [" ".join(block.lower().split()) for block in blocks if block]
        normalized = [item for item in normalized if len(item) >= 20]
        if len(normalized) < 2:
            return False
        seen: set[str] = set()
        for item in normalized:
            if item in seen:
                return True
            seen.add(item)
        return False
