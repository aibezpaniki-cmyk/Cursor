"""ResearchAgent — fetch full article via ResearchManager, then enrich metadata."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import replace
from typing import TYPE_CHECKING

from tap.agents.base import BaseAgent
from tap.agents.context import AgentContext
from tap.agents.results import AgentResult
from tap.analytics.topic_detector import TopicDetector

if TYPE_CHECKING:
    from tap.parsers.research_manager import ResearchManager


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
    """
    Enrich a publication with research metadata.

    When ``ResearchManager`` is available, fetches the full article through
    ``ParserManager`` only (no knowledge of the concrete parser).
    """

    name = "ResearchAgent"
    MAX_KEYWORDS = 8

    def __init__(
        self,
        topic_detector: TopicDetector | None = None,
        research_manager: ResearchManager | None = None,
    ) -> None:
        super().__init__()
        self.topic_detector = topic_detector or TopicDetector()
        self.research_manager = research_manager

    def run(self, context: AgentContext) -> AgentResult:
        publication = context.publication
        assert publication is not None

        manager = context.research_manager or self.research_manager
        parsed_payload: dict = {}
        content = publication.text or ""
        title = publication.title or ""
        language_hint = ""

        if manager is not None and publication.url:
            article = manager.try_fetch(publication.url)
            if article is not None:
                if article.content.strip():
                    content = article.content
                    # Prefer fuller body for downstream rewrite when RSS summary is short
                    if len(article.content) > len(publication.text or ""):
                        publication = replace(
                            publication,
                            text=article.content,
                            title=article.title or publication.title,
                        )
                        if article.images and not publication.image:
                            publication = replace(
                                publication,
                                image=article.images[0],
                            )
                if article.title.strip():
                    title = article.title
                language_hint = article.language or ""
                parsed_payload = {
                    "author": article.author,
                    "published_at": article.published_at,
                    "images": list(article.images),
                    "size": article.size,
                    "url": article.url,
                }
                context.extras["parsed_article"] = article.to_dict()

        summary = ""
        if isinstance(publication.metadata, dict):
            summary = str(publication.metadata.get("summary", "") or "")

        detector = context.topic_detector or self.topic_detector
        topic = detector.detect(
            title=title,
            content=content,
            summary=summary,
        )
        language = language_hint or detect_language(title, content)
        category = topic
        keywords = extract_keywords(title, content, limit=self.MAX_KEYWORDS)

        research = {
            "topic": topic,
            "language": language,
            "category": category,
            "keywords": keywords,
        }
        if parsed_payload:
            research["article"] = parsed_payload

        context.research = research
        context.publication = publication

        metadata = dict(publication.metadata or {})
        metadata["research"] = research
        if keywords and not metadata.get("keywords"):
            metadata["keywords"] = keywords
        if parsed_payload.get("author"):
            metadata["author"] = parsed_payload["author"]
        if parsed_payload.get("published_at"):
            metadata["published_at"] = parsed_payload["published_at"]
        context.publication = replace(publication, metadata=metadata)

        self.logger.info(
            "ResearchAgent: topic=%s language=%s keywords=%s parsed=%s url=%s",
            topic,
            language,
            keywords,
            bool(parsed_payload),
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
