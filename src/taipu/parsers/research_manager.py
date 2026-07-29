"""ResearchManager — research facade over ParserManager only."""

from __future__ import annotations

from typing import Any

from taipu.logger import get_logger
from taipu.parsers.base_parser import ParsedArticle, ParserError
from taipu.parsers.parser_manager import ParserManager


class ResearchManager:
    """
    High-level research entry point.

    Uses **only** ``ParserManager`` and never inspects which concrete
    parser produced the article.
    """

    def __init__(self, parser_manager: ParserManager) -> None:
        self.parser_manager = parser_manager
        self.logger = get_logger()
        self.last_article: ParsedArticle | None = None
        self.last_error: str | None = None

    def fetch(self, url: str) -> ParsedArticle:
        """
        Fetch a normalized article for ``url``.

        Raises ``ParserError`` when every parser in the chain fails.
        """
        self.last_error = None
        article = self.parser_manager.parse(url)
        self.last_article = article
        self.logger.info(
            "ResearchManager: fetched url=%s size=%s language=%s",
            article.url,
            article.size,
            article.language or "unknown",
        )
        return article

    def try_fetch(self, url: str) -> ParsedArticle | None:
        """Like ``fetch``, but returns ``None`` on failure instead of raising."""
        try:
            return self.fetch(url)
        except ParserError as exc:
            self.last_error = str(exc)
            self.last_article = None
            self.logger.warning("ResearchManager: fetch failed for %s (%s)", url, exc)
            return None

    def research(self, url: str) -> dict[str, Any]:
        """
        Return a research payload built from the parsed article.

        Does not expose parser identity — only article fields and size.
        """
        article = self.fetch(url)
        return {
            "title": article.title,
            "content": article.content,
            "author": article.author,
            "published_at": article.published_at,
            "language": article.language,
            "url": article.url,
            "images": list(article.images),
            "size": article.size,
            "metadata": dict(article.metadata),
        }
