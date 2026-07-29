"""Factory for resolving a single AI provider by name (manual selection)."""

from __future__ import annotations

from typing import Any

from tap.logger import get_logger
from tap.providers.base_provider import BaseProvider
from tap.providers.huggingface_provider import HuggingFaceProvider
from tap.providers.hydra_provider import HydraProvider
from tap.providers.mock_provider import MockProvider
from tap.providers.openrouter_provider import OpenRouterProvider
from tap.providers.settings import ProviderConfig


class ProviderFactory:
    """
    Build one provider instance by name.

    Prefer ``ProviderManager`` for automatic fallback. This factory remains
    useful for targeted manual selection and tests.
    """

    DEFAULT_PROVIDER = "mock"
    SUPPORTED_PROVIDERS = (
        "mock",
        "openrouter",
        "hydra",
        "huggingface",
        "gemini",
    )

    @classmethod
    def get_provider(
        cls,
        name: str | None = None,
        ai_providers: dict[str, Any] | None = None,
    ) -> BaseProvider:
        """
        Return a provider instance for ``name``.

        Raises
        ------
        ValueError
            If the name is unknown.
        NotImplementedError
            If the name is reserved but not implemented yet.
        RuntimeError
            If required settings for a real provider are missing.
        """
        logger = get_logger()
        raw = cls.DEFAULT_PROVIDER if name is None else str(name).strip()
        key = raw.lower() or cls.DEFAULT_PROVIDER
        settings = ai_providers if isinstance(ai_providers, dict) else {}

        if key not in cls.SUPPORTED_PROVIDERS:
            supported = ", ".join(cls.SUPPORTED_PROVIDERS)
            logger.error("Unknown AI provider: %s", key)
            raise ValueError(
                f"Unknown AI provider: {key!r}. Supported values: {supported}"
            )

        if key == "mock":
            logger.info("Using AI provider: mock")
            return MockProvider()

        if key == "gemini":
            logger.error("AI provider is not implemented yet: gemini")
            raise NotImplementedError(
                "AI provider 'gemini' is not implemented yet."
            )

        config = ProviderConfig.from_dict(key, settings.get(key, {}))
        if not config.is_ready():
            raise RuntimeError(
                f"AI provider {key!r} is not configured "
                "(need enabled, api_key, base_url, model)."
            )

        builders = {
            "openrouter": OpenRouterProvider,
            "hydra": HydraProvider,
            "huggingface": HuggingFaceProvider,
        }
        logger.info("Using AI provider: %s", key)
        return builders[key](config)
