"""ResearchAgent — extract topic, language, category, and keywords."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import replace

from agents.base import BaseAgent
from agents.context import AgentContext
from agents.results import AgentResult
from analytics.topic_detector import TopicDetector


_WORD_RE = re.compile(r"[a-zA-Zа-яА-ЯёЁ]{4,}")
_CYRILLIC_RE = re.compile(r"[а-яА-ЯёЁ]")
_LATIN_RE = re.compile(r"[a-zA-Z]")

_STOPWORDS = frozenset(
    {
        "это",
        "как",
        "для",
        "что",
        "или",
        "при",
        "также",
        "после",
        "быть",
        "есть",
        "будет",
        "были",
        "которые",
        "который",
        "которая",
        "этом",
        "этой",
        "того",
        "только",
        "можно",
        "нужно",
        "более",
        "менее",
        "очень",
        "между",
        "через",
        "the",
        "and",
        "for",
        "with",
        "that",
        "this",
        "from",
        "have",
        "will",
        "are",
        "was",
        "were",
        "been",
        "their",
        "about",
        "into",
        "over",
    }
)


class ResearchAgent(BaseAgent):
    """Enrich a publication with research metadata."""

    name = "ResearchAgent"
    MAX_KEYWORDS = 8

    def __init__(self, topic_detector: TopicDetector | None = None) -> None:
        super().__init__()
        self.topic_detector = topic_detector or TopicDetector()

    def run(self, context: AgentContext) -> AgentResult:
        publication = context.publication
        assert publication is not None

        summary = ""
        if isinstance(publication.metadata, dict):
            summary = str(publication.metadata.get("summary", "") or "")

        detector = context.topic_detector or self.topic_detector
        topic = detector.detect(
            title=publication.title,
            content=publication.text or "",
            summary=summary,
        )
        language = detect_language(publication.title, publication.text or "")
        category = topic
        keywords = extract_keywords(
            publication.title,
            publication.text or "",
            limit=self.MAX_KEYWORDS,
        )

        research = {
            "topic": topic,
            "language": language,
            "category": category,
            "keywords": keywords,
        }
        context.research = research

        metadata = dict(publication.metadata or {})
        metadata["research"] = research
        if keywords and not metadata.get("keywords"):
            metadata["keywords"] = keywords
        context.publication = replace(publication, metadata=metadata)

        self.logger.info(
            "ResearchAgent: topic=%s language=%s keywords=%s url=%s",
            topic,
            language,
            keywords,
            publication.url,
        )
        return self._ok(message="research complete", data=research)


def detect_language(title: str, text: str) -> str:
    """Heuristic language detection: ru / en / mixed / unknown."""
    blob = f"{title} {text}"
    cyr = len(_CYRILLIC_RE.findall(blob))
    lat = len(_LATIN_RE.findall(blob))
    total = cyr + lat
    if total == 0:
        return "unknown"
    if cyr / total >= 0.6:
        return "ru"
    if lat / total >= 0.6:
        return "en"
    return "mixed"


def extract_keywords(title: str, text: str, limit: int = 8) -> list[str]:
    """Extract frequent content words as keywords."""
    blob = f"{title} {title} {text}".lower()
    words = [
        word
        for word in _WORD_RE.findall(blob)
        if word not in _STOPWORDS and not word.isdigit()
    ]
    if not words:
        return []
    counts = Counter(words)
    return [word for word, _ in counts.most_common(limit)]
