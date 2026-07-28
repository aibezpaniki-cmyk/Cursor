"""Content processing layer between sources and publishers."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from logger import get_logger
from rss import RSSEntry


@dataclass(slots=True)
class Publication:
    """
    Normalized publication ready for downstream publishers.

    This is the common content object that all future processing steps
    (rewrite, summarization, images, translation, etc.) will enrich.
    """

    title: str
    text: str
    url: str
    source: str
    published: str
    tags: list[str] = field(default_factory=list)
    image: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


class Processor:
    """
    Universal content processing entry point.

    Today the processor only maps ``RSSEntry`` → ``Publication``.
    Later it will host AI rewrite, summarization, SEO, images, and more.
    """

    def __init__(self) -> None:
        self.logger = get_logger()

    def process(self, entry: RSSEntry) -> Publication | None:
        """
        Convert an RSS entry into a ``Publication``.

        No rewriting is performed yet — fields are mapped as-is.
        Returns ``None`` if the entry cannot be processed.
        """
        try:
            if entry is None:
                self.logger.error("Processor.process failed: entry is None")
                return None

            publication = Publication(
                title=entry.title or "",
                text=entry.summary or "",
                url=entry.url or "",
                source=entry.source or "",
                published=entry.published or "",
                tags=[],
                image=None,
                metadata={},
            )

            if not publication.url:
                self.logger.error(
                    "Processor.process failed: publication url is empty "
                    "(source=%s, title=%s)",
                    publication.source,
                    publication.title,
                )
                return None

            self.logger.debug(
                "Processed RSS entry into Publication: %s",
                publication.url,
            )
            return publication
        except Exception as exc:  # noqa: BLE001
            self.logger.exception("Processor.process failed unexpectedly: %s", exc)
            return None
