"""Factory for resolving a single AI provider by name (manual selection)."""

from __future__ import annotations

from typing import Any

from taipu.logger import get_logger
from taipu.providers.base_provider import BaseProvider
from taipu.providers.huggingface_provider import HuggingFaceProvider
from taipu.providers.hydra_provider import HydraProvider
from taipu.providers.mock_provider import MockProvider
from taipu.providers.openrouter_provider import OpenRouterProvider
from taipu.providers.settings import ProviderConfig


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
            raise ValueError(f"Unknown AI provider: {key!r}. Supported values: {supported}")

        if key == "mock":
            logger.info("Using AI provider: mock")
            return MockProvider()

        config = ProviderConfig.from_dict(key, settings.get(key, {}))
        if not config.is_ready():
            raise RuntimeError(
                f"AI provider {key!r} is not configured "
                "(need enabled, api_key, base_url, model)."
            )

        builders: dict[str, type[OpenRouterProvider | HydraProvider | HuggingFaceProvider]] = {
            "openrouter": OpenRouterProvider,
            "hydra": HydraProvider,
            "huggingface": HuggingFaceProvider,
        }
        logger.info("Using AI provider: %s", key)
        return builders[key](config)
