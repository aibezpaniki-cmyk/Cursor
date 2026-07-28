"""Factory for resolving AI providers by configuration name."""

from __future__ import annotations

from logger import get_logger
from providers.base_provider import BaseProvider
from providers.mock_provider import MockProvider


class ProviderFactory:
    """
    Build provider instances by name.

    Supported names:
    - ``mock`` — implemented (no-op)
    - ``huggingface`` — reserved, not implemented
    - ``openrouter`` — reserved, not implemented
    - ``gemini`` — reserved, not implemented

    Default provider is ``mock``.
    """

    DEFAULT_PROVIDER = "mock"
    SUPPORTED_PROVIDERS = ("mock", "huggingface", "openrouter", "gemini")

    @classmethod
    def get_provider(cls, name: str | None = None) -> BaseProvider:
        """
        Return a provider instance for ``name``.

        Parameters
        ----------
        name:
            Provider key from config (``ai_provider``). Empty / ``None``
            falls back to ``mock``.

        Raises
        ------
        ValueError
            If the name is unknown.
        NotImplementedError
            If the name is reserved but not implemented yet.
        """
        logger = get_logger()
        raw = cls.DEFAULT_PROVIDER if name is None else str(name).strip()
        key = raw.lower() or cls.DEFAULT_PROVIDER

        if key not in cls.SUPPORTED_PROVIDERS:
            supported = ", ".join(cls.SUPPORTED_PROVIDERS)
            logger.error("Unknown AI provider: %s", key)
            raise ValueError(
                f"Unknown AI provider: {key!r}. Supported values: {supported}"
            )

        if key == "mock":
            logger.info("Using AI provider: mock")
            return MockProvider()

        logger.error("AI provider is not implemented yet: %s", key)
        raise NotImplementedError(
            f"AI provider {key!r} is not implemented yet. "
            f"Use {cls.DEFAULT_PROVIDER!r} for now."
        )
