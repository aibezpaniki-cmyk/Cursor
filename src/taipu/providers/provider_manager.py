"""Automatic AI provider selection with fallback chain."""

from __future__ import annotations

import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

from taipu.logger import get_logger
from taipu.providers.base_provider import BaseProvider
from taipu.providers.huggingface_provider import HuggingFaceProvider
from taipu.providers.hydra_provider import HydraProvider
from taipu.providers.mock_provider import MockProvider
from taipu.providers.openrouter_provider import OpenRouterProvider
from taipu.providers.prompt_manager import PromptManager, PromptNotFoundError
from taipu.providers.settings import ProviderConfig

if TYPE_CHECKING:
    from taipu.processor import Publication


class ProviderManager:
    """
    Try AI providers in order until one succeeds.

    Prompt text is loaded via ``PromptManager`` (no hardcoded prompts).

    When ``ai_provider`` is ``auto``, the fallback chain is:
    1. OpenRouter
    2. Hydra
    3. HuggingFace
    4. Return the original ``Publication`` unchanged

    When ``ai_provider`` is a specific name (including ``mock``), only that
    provider is used.
    """

    CHAIN = ("openrouter", "hydra", "huggingface")
    DEFAULT_PROMPT = "telegram"
    DEFAULT_MODE = "auto"

    def __init__(
        self,
        ai_providers: dict[str, Any] | None = None,
        prompts_dir: str | Path | None = None,
        prompt_manager: PromptManager | None = None,
        ai_provider: str = DEFAULT_MODE,
    ) -> None:
        self.logger = get_logger()
        self.ai_providers = ai_providers if isinstance(ai_providers, dict) else {}
        self.ai_provider = (ai_provider or self.DEFAULT_MODE).strip().lower() or self.DEFAULT_MODE
        self.prompt_manager = prompt_manager or PromptManager(prompts_dir)
        self._providers = self._build_providers()
        self.last_provider: str = ""
        self.last_model: str = ""
        self.last_duration: float = 0.0

    def _provider_builders(
        self,
    ) -> dict[str, type[OpenRouterProvider | HydraProvider | HuggingFaceProvider]]:
        return {
            "openrouter": OpenRouterProvider,
            "hydra": HydraProvider,
            "huggingface": HuggingFaceProvider,
        }

    def _mock_config(self) -> ProviderConfig:
        return ProviderConfig(
            name="mock",
            api_key="mock",
            base_url="mock://local",
            model="mock",
            enabled=True,
            timeout=1,
        )

    def _build_providers(self) -> list[tuple[str, BaseProvider, ProviderConfig]]:
        network_builders = self._provider_builders()
        known = set(network_builders) | {"mock"}
        if self.ai_provider == "auto":
            names: tuple[str, ...] = self.CHAIN
        elif self.ai_provider in known:
            names = (self.ai_provider,)
        else:
            self.logger.error(
                "ProviderManager: unknown ai_provider=%s; no providers registered",
                self.ai_provider,
            )
            return []

        providers: list[tuple[str, BaseProvider, ProviderConfig]] = []
        for name in names:
            if name == "mock":
                config = self._mock_config()
                providers.append((name, MockProvider(), config))
                self.logger.info("ProviderManager: registered provider %s", name)
                continue

            raw = self.ai_providers.get(name, {})
            config = ProviderConfig.from_dict(name, raw if isinstance(raw, dict) else {})
            if not config.is_ready():
                self.logger.warning(
                    "ProviderManager: skip %s (disabled or incomplete config)",
                    name,
                )
                continue
            builder = network_builders[name]
            providers.append((name, builder(config), config))
            self.logger.info("ProviderManager: registered provider %s", name)

        if not providers:
            self.logger.warning(
                "ProviderManager: no AI providers configured; "
                "publications will pass through unchanged"
            )
        return providers

    def _build_variables(self, publication: Publication) -> dict[str, str]:
        return {
            "text": getattr(publication, "text", "") or "",
            "title": getattr(publication, "title", "") or "",
            "source": getattr(publication, "source", "") or "",
            "url": getattr(publication, "url", "") or "",
            "date": getattr(publication, "published", "") or "",
        }

    def rewrite(
        self,
        publication: Publication,
        prompt: str = DEFAULT_PROMPT,
    ) -> Publication:
        """
        Rewrite ``publication.text`` using the first available provider.

        ``prompt`` is a template name from ``prompts/`` (for example
        ``telegram``, ``summary``). On total failure returns the original
        publication so the pipeline can continue.
        """
        self.last_provider = ""
        self.last_model = ""
        self.last_duration = 0.0

        if publication is None:
            self.logger.error("ProviderManager.rewrite failed: publication is None")
            return publication

        try:
            rendered_prompt = self.prompt_manager.render(
                prompt,
                self._build_variables(publication),
            )
        except PromptNotFoundError as exc:
            self.logger.error("ProviderManager: %s", exc)
            return publication
        except Exception as exc:  # noqa: BLE001
            self.logger.exception(
                "ProviderManager: failed to render prompt %s: %s",
                prompt,
                exc,
            )
            return publication

        if not self._providers:
            self.logger.info("ProviderManager: no providers available, keeping original text")
            return publication

        for name, provider, config in self._providers:
            started = time.perf_counter()
            try:
                self.logger.info(
                    "ProviderManager: trying provider %s (prompt=%s)",
                    name,
                    prompt,
                )
                result = provider.rewrite(publication, rendered_prompt)
                duration = time.perf_counter() - started
                if result is None:
                    self.logger.error(
                        "ProviderManager: %s returned None, trying next",
                        name,
                    )
                    continue
                if not str(getattr(result, "text", "") or "").strip():
                    self.logger.error(
                        "ProviderManager: %s returned empty text, trying next",
                        name,
                    )
                    continue
                self.last_provider = name
                self.last_model = config.model
                self.last_duration = duration
                self.logger.info(
                    "ProviderManager: success with provider %s (%.2fs)",
                    name,
                    duration,
                )
                return result
            except Exception as exc:  # noqa: BLE001 — fall through to next provider
                self.last_duration = time.perf_counter() - started
                self.logger.error(
                    "ProviderManager: provider %s failed: %s",
                    name,
                    exc,
                )
                continue

        self.logger.warning("ProviderManager: all providers failed; returning original publication")
        return publication
