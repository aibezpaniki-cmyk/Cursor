"""Deterministic offline AI provider for tests and dry-run."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from taipu.logger import get_logger
from taipu.providers.base_provider import BaseProvider

if TYPE_CHECKING:
    from taipu.processor import Publication


class MockProvider(BaseProvider):
    """
    Offline provider that never touches the network.

    Produces a deterministic rewrite so tests and dry-runs can assert that
    the AI stage ran without depending on external APIs.
    """

    MARKER = "[mock-rewrite]"

    def __init__(self) -> None:
        self.logger = get_logger()

    def rewrite(self, publication: Publication, prompt: str = "") -> Publication:
        """Return a deterministic rewrite of ``publication.text``."""
        original = str(getattr(publication, "text", "") or "")
        # Stable transform: marker + original body (prompt length only logged).
        rewritten = f"{self.MARKER}\n{original}".rstrip() + "\n"
        self.logger.debug(
            "MockProvider.rewrite: deterministic rewrite for url=%s (prompt_len=%s)",
            getattr(publication, "url", None),
            len(prompt or ""),
        )
        return replace(publication, text=rewritten)
