"""Abstract base for AI content providers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from taipu.processor import Publication


class BaseProvider(ABC):
    """
    Contract for every AI provider adapter.

    Concrete providers must implement ``rewrite`` and return a
    ``Publication``. The rendered prompt text is supplied by
    ``ProviderManager`` / ``PromptManager``.
    """

    @abstractmethod
    def rewrite(
        self,
        publication: Publication,
        prompt: str,
    ) -> Publication:
        """
        Transform ``publication`` using the provided prompt text.

        Implementations should change only ``publication.text`` unless a
        future feature explicitly requires more. Must return a
        ``Publication`` instance.
        """
        raise NotImplementedError
