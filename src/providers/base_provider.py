"""Abstract base for AI content providers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from processor import Publication


class BaseProvider(ABC):
    """
    Contract for every AI provider adapter.

    Concrete providers must implement ``rewrite`` and return a
    ``Publication``. New providers should be registered in
    ``ProviderFactory`` so ``Processor`` / ``main`` stay unchanged.
    """

    @abstractmethod
    def rewrite(self, publication: Publication) -> Publication:
        """
        Transform or enrich a publication.

        Implementations may rewrite text, title, tags, metadata, etc.
        Must always return a ``Publication`` instance.
        """
        raise NotImplementedError
