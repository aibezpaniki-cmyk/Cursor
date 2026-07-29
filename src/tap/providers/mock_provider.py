"""No-op AI provider used as the default adapter."""

from __future__ import annotations

from typing import TYPE_CHECKING

from tap.logger import get_logger
from tap.providers.base_provider import BaseProvider

if TYPE_CHECKING:
    from tap.processor import Publication


class MockProvider(BaseProvider):
    """
    Placeholder provider that does not call any external AI API.

    Returns the incoming publication unchanged. Useful for local runs
    and as the default until real providers are implemented.
    """

    def __init__(self) -> None:
        self.logger = get_logger()

    def rewrite(self, publication: Publication, prompt: str = "") -> Publication:
        """Return ``publication`` as-is without modifications."""
        self.logger.debug(
            "MockProvider.rewrite: passthrough for url=%s (prompt_len=%s)",
            getattr(publication, "url", None),
            len(prompt or ""),
        )
        return publication
