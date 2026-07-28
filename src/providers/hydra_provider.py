"""Hydra AI provider (OpenAI-compatible API)."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from logger import get_logger
from providers.base_provider import BaseProvider
from providers.settings import ProviderConfig, openai_chat_rewrite

if TYPE_CHECKING:
    from processor import Publication


class HydraProvider(BaseProvider):
    """Rewrite publication text via Hydra AI chat completions."""

    def __init__(self, config: ProviderConfig) -> None:
        self.config = config
        self.logger = get_logger()

    def rewrite(self, publication: Publication) -> Publication:
        """Return a copy of ``publication`` with rewritten ``text`` only."""
        source = (publication.text or publication.title or "").strip()
        rewritten = openai_chat_rewrite(
            provider_name="hydra",
            config=self.config,
            source_text=source,
        )
        updated = replace(publication, text=rewritten)
        self.logger.info("HydraProvider rewrite succeeded: %s", publication.url)
        return updated
