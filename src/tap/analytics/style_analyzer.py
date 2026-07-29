"""Publication style metrics."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass

from tap.logger import get_logger

_SENTENCE_RE = re.compile(r"[^.!?…]+[.!?…]+|[^.!?…]+$")
_URL_RE = re.compile(r"https?://\S+|www\.\S+", re.IGNORECASE)
_EMOJI_RE = re.compile(
    "["
    "\U0001F300-\U0001FAFF"
    "\U00002700-\U000027BF"
    "\U0001F1E0-\U0001F1FF"
    "]+",
    flags=re.UNICODE,
)


@dataclass(slots=True)
class StyleMetrics:
    """Aggregated writing-style metrics."""

    avg_text_length: float = 0.0
    avg_sentence_length: float = 0.0
    emoji_frequency: float = 0.0
    caps_frequency: float = 0.0
    link_frequency: float = 0.0
    samples: int = 0

    def to_dict(self) -> dict[str, float | int]:
        return asdict(self)


class StyleAnalyzer:
    """Analyze stylistic properties of publication texts."""

    def __init__(self) -> None:
        self.logger = get_logger()

    def analyze_texts(self, texts: list[str]) -> StyleMetrics:
        """Compute average style metrics across texts."""
        cleaned = [str(text or "").strip() for text in texts if str(text or "").strip()]
        if not cleaned:
            return StyleMetrics()

        lengths: list[int] = []
        sentence_lengths: list[float] = []
        emoji_freqs: list[float] = []
        caps_freqs: list[float] = []
        link_freqs: list[float] = []

        for text in cleaned:
            lengths.append(len(text))
            sentences = [s.strip() for s in _SENTENCE_RE.findall(text) if s.strip()]
            if sentences:
                sentence_lengths.append(
                    sum(len(sentence) for sentence in sentences) / len(sentences)
                )
            else:
                sentence_lengths.append(float(len(text)))

            emoji_count = len(_EMOJI_RE.findall(text))
            emoji_freqs.append(emoji_count / max(len(text), 1))

            letters = [ch for ch in text if ch.isalpha()]
            if letters:
                caps_freqs.append(
                    sum(1 for ch in letters if ch.isupper()) / len(letters)
                )
            else:
                caps_freqs.append(0.0)

            link_count = len(_URL_RE.findall(text))
            link_freqs.append(link_count / max(len(text), 1))

        metrics = StyleMetrics(
            avg_text_length=round(sum(lengths) / len(lengths), 2),
            avg_sentence_length=round(sum(sentence_lengths) / len(sentence_lengths), 2),
            emoji_frequency=round(sum(emoji_freqs) / len(emoji_freqs), 4),
            caps_frequency=round(sum(caps_freqs) / len(caps_freqs), 4),
            link_frequency=round(sum(link_freqs) / len(link_freqs), 4),
            samples=len(cleaned),
        )
        self.logger.info("StyleAnalyzer: %s", metrics.to_dict())
        return metrics
