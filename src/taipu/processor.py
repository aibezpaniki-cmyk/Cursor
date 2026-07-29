"""Content processing layer between sources and publishers."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from taipu.logger import get_logger
from taipu.providers.provider_manager import ProviderManager
from taipu.rss import RSSEntry


@dataclass(slots=True)
class Publication:
    """
    Normalized publication ready for downstream publishers.

    ``url`` is the original feed link (shown in published messages).
    ``dedup_key`` is the normalized URL used for database / batch dedup.
    """

    title: str
    text: str
    url: str
    source: str
    published: str
    tags: list[str] = field(default_factory=list)
    image: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    dedup_key: str = ""


class Processor:
    """
    Universal content processing entry point.

    Maps ``RSSEntry`` → ``Publication``, then asks ``ProviderManager``
    to rewrite text with a named prompt template.
    """

    DEFAULT_PROMPT = "telegram"

    def __init__(
        self,
        ai_providers: dict[str, Any] | None = None,
        prompts_dir: str | Path | None = None,
        default_prompt: str = DEFAULT_PROMPT,
        ai_provider: str = "auto",
    ) -> None:
        self.logger = get_logger()
        self.default_prompt = (default_prompt or self.DEFAULT_PROMPT).strip() or (
            self.DEFAULT_PROMPT
        )
        self.manager = ProviderManager(
            ai_providers=ai_providers,
            prompts_dir=prompts_dir,
            ai_provider=str(ai_provider or "auto"),
        )

    def rewrite(
        self,
        publication: Publication,
        prompt: str | None = None,
    ) -> Publication:
        """
        Rewrite an existing publication using a prompt template name.

        Examples:
            ``processor.rewrite(publication, prompt="telegram")``
            ``processor.rewrite(publication, prompt="summary")``
        """
        prompt_name = (prompt or self.default_prompt).strip() or self.default_prompt
        return self.manager.rewrite(publication, prompt=prompt_name)

    def process(
        self,
        entry: RSSEntry,
        prompt: str | None = None,
    ) -> Publication | None:
        """
        Convert an RSS entry into a ``Publication`` and run AI rewrite.

        ``prompt`` selects a template from ``prompts/`` (default: telegram).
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
                    "Processor.process failed: publication url is empty " "(source=%s, title=%s)",
                    publication.source,
                    publication.title,
                )
                return None

            publication = self.rewrite(publication, prompt=prompt)

            self.logger.debug(
                "Processed RSS entry into Publication: %s",
                publication.url,
            )
            return publication
        except Exception as exc:  # noqa: BLE001
            self.logger.exception("Processor.process failed unexpectedly: %s", exc)
            return None
