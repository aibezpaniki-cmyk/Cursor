"""Automatic AI provider selection with configurable per-task routing."""

from __future__ import annotations

import time
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from taipu.errors import (
    ProviderAuthError,
    ProviderPermanentError,
    ProviderRateLimitError,
    ProviderTransientError,
)
from taipu.logger import get_logger
from taipu.providers.base_provider import BaseProvider
from taipu.providers.huggingface_provider import HuggingFaceProvider
from taipu.providers.hydra_provider import HydraProvider
from taipu.providers.mock_provider import MockProvider
from taipu.providers.openai_compatible_provider import OpenAICompatibleProvider
from taipu.providers.openrouter_provider import OpenRouterProvider
from taipu.providers.prompt_manager import PromptManager, PromptNotFoundError
from taipu.providers.rewrite_cache import RewriteCache
from taipu.providers.settings import ProviderConfig
from taipu.shutdown import wait_interruptible

if TYPE_CHECKING:
    from taipu.processor import Publication

PROVIDER_RATE_LIMIT_MAX_SLEEP_SECONDS = 5.0


class ProviderManager:
    """
    Try AI providers in order until one succeeds.

    Prompt text is loaded via ``PromptManager`` (no hardcoded prompts).

    When ``ai_provider`` is ``auto``, providers are chosen from the configured
    routing table per task (rewrite / summary / title / seo), falling back to
    ``routing["default"]`` and then the legacy chain
    (openrouter → hydra → huggingface).

    When ``ai_provider`` is a specific name (including ``mock``), only that
    provider is used for every task.

    Budget controls:
    - ``max_input_chars`` truncates content fed into prompts
    - ``max_llm_calls_per_run`` caps live provider calls per run
    - ``RewriteCache`` (sha256 of prompt_version+prompt+content) skips repeat LLM work
    """

    LEGACY_CHAIN = ("openrouter", "hydra", "huggingface")
    CHAIN = LEGACY_CHAIN  # backward compatibility
    DEFAULT_PROMPT = "telegram"
    DEFAULT_MODE = "auto"
    DEFAULT_MAX_INPUT_CHARS = 8000
    DEFAULT_MAX_LLM_CALLS = 20
    PROMPT_TO_TASK = {
        "telegram": "rewrite",
        "summary": "summary",
        "title": "title",
        "seo": "seo",
    }
    ROUTING_KEYS = frozenset({"rewrite", "summary", "title", "seo", "default"})
    META_KEYS = frozenset({"providers", "routing"})

    def __init__(
        self,
        ai_providers: dict[str, Any] | None = None,
        prompts_dir: str | Path | None = None,
        prompt_manager: PromptManager | None = None,
        ai_provider: str = DEFAULT_MODE,
        *,
        max_input_chars: int = DEFAULT_MAX_INPUT_CHARS,
        max_llm_calls_per_run: int = DEFAULT_MAX_LLM_CALLS,
        rewrite_cache: RewriteCache | None = None,
        cache_db_path: str | Path | None = None,
        rewrite_cache_ttl_hours: float = 168.0,
    ) -> None:
        self.logger = get_logger()
        self.ai_providers = ai_providers if isinstance(ai_providers, dict) else {}
        self.ai_provider = (ai_provider or self.DEFAULT_MODE).strip().lower() or self.DEFAULT_MODE
        self.prompt_manager = prompt_manager or PromptManager(prompts_dir)
        self.max_input_chars = max(1, int(max_input_chars or self.DEFAULT_MAX_INPUT_CHARS))
        self.max_llm_calls_per_run = max(
            0,
            int(
                max_llm_calls_per_run
                if max_llm_calls_per_run is not None
                else self.DEFAULT_MAX_LLM_CALLS
            ),
        )
        self.rewrite_cache: RewriteCache | None
        if rewrite_cache is not None:
            self.rewrite_cache = rewrite_cache
        elif cache_db_path is not None:
            self.rewrite_cache = RewriteCache(
                cache_db_path,
                ttl_hours=rewrite_cache_ttl_hours,
            )
        else:
            self.rewrite_cache = None
        legacy_raw, custom_raw, routing_raw = self._split_config(self.ai_providers)
        self._routing = self._parse_routing(routing_raw)
        self._registry = self._build_registry(legacy_raw, custom_raw)
        self._validate_routing()
        self.last_provider: str = ""
        self.last_model: str = ""
        self.last_duration: float = 0.0
        self.llm_calls_this_run: int = 0
        self.cache_hits_this_run: int = 0
        self._skipped_providers: set[str] = set()

    def reset_run_budget(self) -> None:
        """Reset per-run LLM call counters (call at the start of each pipeline run)."""
        self.llm_calls_this_run = 0
        self.cache_hits_this_run = 0
        self._skipped_providers.clear()

    def close(self) -> None:
        """Close owned HTTP sessions (OpenAI-compatible providers)."""
        seen: set[int] = set()
        for provider, _config in self._registry.values():
            provider_id = id(provider)
            if provider_id in seen:
                continue
            seen.add(provider_id)
            close_fn = getattr(provider, "close", None)
            if callable(close_fn):
                try:
                    close_fn()
                except Exception:  # noqa: BLE001
                    self.logger.exception(
                        "ProviderManager.close: failed to close provider %s",
                        getattr(_config, "name", provider),
                    )

    @classmethod
    def _split_config(
        cls,
        raw: dict[str, Any],
    ) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
        legacy: dict[str, Any] = {}
        custom: dict[str, Any] = {}
        routing: dict[str, Any] = {}
        for key, value in raw.items():
            lowered = str(key).strip().lower()
            if lowered == "providers" and isinstance(value, dict):
                custom = dict(value)
            elif lowered == "routing" and isinstance(value, dict):
                routing = dict(value)
            else:
                legacy[lowered] = value
        return legacy, custom, routing

    @property
    def _providers(self) -> list[tuple[str, BaseProvider, ProviderConfig]]:
        """Backward-compatible view of the rewrite-task provider chain."""
        return self._providers_for_task("rewrite")

    def _parse_routing(self, raw: dict[str, Any]) -> dict[str, list[str]]:
        parsed: dict[str, list[str]] = {}
        for task, names in raw.items():
            key = str(task).strip().lower()
            if not key:
                continue
            if isinstance(names, list):
                parsed[key] = [str(name).strip().lower() for name in names if str(name).strip()]
            elif isinstance(names, str) and names.strip():
                parsed[key] = [names.strip().lower()]
        return parsed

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

    def _build_registry(
        self,
        legacy_raw: dict[str, Any],
        custom_raw: dict[str, Any],
    ) -> dict[str, tuple[BaseProvider, ProviderConfig]]:
        registry: dict[str, tuple[BaseProvider, ProviderConfig]] = {}
        network_builders = self._provider_builders()

        config = self._mock_config()
        registry["mock"] = (MockProvider(), config)
        self.logger.info("ProviderManager: registered provider mock")

        for name, raw in legacy_raw.items():
            if name in self.META_KEYS or name == "mock":
                continue
            if name not in network_builders:
                self.logger.warning("ProviderManager: unknown legacy provider %s", name)
                continue
            settings = raw if isinstance(raw, dict) else {}
            config = ProviderConfig.from_dict(name, settings)
            if not config.is_ready():
                self.logger.warning(
                    "ProviderManager: skip %s (disabled or incomplete config)",
                    name,
                )
                continue
            builder = network_builders[name]
            registry[name] = (builder(config), config)
            self.logger.info("ProviderManager: registered provider %s", name)

        for name, raw in custom_raw.items():
            key = str(name).strip().lower()
            if not key:
                continue
            settings = raw if isinstance(raw, dict) else {}
            provider_type = str(settings.get("type", "") or "").strip().lower()
            if provider_type != "openai_compatible":
                self.logger.warning(
                    "ProviderManager: skip %s (unsupported type %r)",
                    key,
                    provider_type or "missing",
                )
                continue
            config = ProviderConfig.from_dict(key, settings)
            if not config.is_ready():
                self.logger.warning(
                    "ProviderManager: skip %s (disabled or incomplete config)",
                    key,
                )
                continue
            registry[key] = (OpenAICompatibleProvider(config), config)
            self.logger.info("ProviderManager: registered provider %s", key)

        if len(registry) == 1 and "mock" in registry:
            self.logger.warning(
                "ProviderManager: no network AI providers configured; "
                "publications will pass through unchanged unless mock is routed"
            )
        return registry

    def _validate_routing(self) -> None:
        for task, names in self._routing.items():
            for name in names:
                if name not in self._registry:
                    self.logger.error(
                        "ProviderManager: unknown provider %s in routing[%s], skipping",
                        name,
                        task,
                    )

    def _task_for_prompt(self, prompt: str) -> str:
        return self.PROMPT_TO_TASK.get(prompt, "default")

    def _resolve_chain_names(self, task: str) -> tuple[str, ...]:
        known = set(self._registry)
        if self.ai_provider == "auto":
            routed = self._routing.get(task) or self._routing.get("default")
            if routed:
                names = tuple(name for name in routed if name in known)
                if names:
                    return names
            return self.LEGACY_CHAIN
        if self.ai_provider in known:
            return (self.ai_provider,)
        self.logger.error(
            "ProviderManager: unknown ai_provider=%s; no providers registered",
            self.ai_provider,
        )
        return ()

    def _providers_for_task(self, task: str) -> list[tuple[str, BaseProvider, ProviderConfig]]:
        providers: list[tuple[str, BaseProvider, ProviderConfig]] = []
        for name in self._resolve_chain_names(task):
            if name in self._skipped_providers:
                continue
            entry = self._registry.get(name)
            if entry is None:
                continue
            provider, config = entry
            providers.append((name, provider, config))
        return providers

    def _truncate(self, text: str) -> str:
        if len(text) <= self.max_input_chars:
            return text
        self.logger.warning(
            "ProviderManager: truncating input %s → %s chars",
            len(text),
            self.max_input_chars,
        )
        return text[: self.max_input_chars]

    def _budget_exhausted(self) -> bool:
        return (
            self.max_llm_calls_per_run > 0 and self.llm_calls_this_run >= self.max_llm_calls_per_run
        )

    def _handle_provider_success(
        self,
        *,
        publication: Publication,
        result: Publication,
        name: str,
        config: ProviderConfig,
        duration: float,
        prompt: str,
        prompt_version: str,
        rendered_prompt: str,
        content_key: str,
    ) -> Publication:
        self.last_provider = name
        self.last_model = config.model
        self.last_duration = duration
        if self.rewrite_cache is not None:
            self.rewrite_cache.set(
                model=config.model,
                prompt_version=prompt_version,
                prompt=rendered_prompt,
                content=content_key,
                result_text=str(result.text),
                prompt_name=prompt,
            )
        self.logger.info(
            "ProviderManager: success with provider %s (%.2fs)",
            name,
            duration,
        )
        return result

    def _retry_provider_after_rate_limit(
        self,
        *,
        name: str,
        provider: BaseProvider,
        config: ProviderConfig,
        publication: Publication,
        rendered_prompt: str,
        prompt: str,
        prompt_version: str,
        content_key: str,
        task: str,
        sleep_for: float,
    ) -> Publication | None:
        if wait_interruptible(sleep_for):
            self.logger.info(
                "ProviderManager: shutdown requested during rate-limit wait; keeping original"
            )
            return publication
        if self._budget_exhausted():
            self.logger.warning(
                "ProviderManager: LLM budget exhausted (%s calls); keeping original",
                self.llm_calls_this_run,
            )
            return publication
        started = time.perf_counter()
        try:
            self.logger.info(
                "ProviderManager: retrying provider %s after rate limit (prompt=%s task=%s)",
                name,
                prompt,
                task,
            )
            self.llm_calls_this_run += 1
            result = provider.rewrite(publication, rendered_prompt)
            duration = time.perf_counter() - started
            if result is None or not str(getattr(result, "text", "") or "").strip():
                return None
            return self._handle_provider_success(
                publication=publication,
                result=result,
                name=name,
                config=config,
                duration=duration,
                prompt=prompt,
                prompt_version=prompt_version,
                rendered_prompt=rendered_prompt,
                content_key=content_key,
            )
        except (
            ProviderAuthError,
            ProviderPermanentError,
            ProviderRateLimitError,
            ProviderTransientError,
        ) as exc:
            self.last_duration = time.perf_counter() - started
            self.logger.error(
                "ProviderManager: provider %s rate-limit retry failed: %s",
                name,
                exc,
            )
            return None
        except Exception as exc:  # noqa: BLE001
            self.last_duration = time.perf_counter() - started
            self.logger.exception(
                "ProviderManager: provider %s rate-limit retry failed: %s",
                name,
                exc,
            )
            return None

    def _build_variables(self, publication: Publication) -> dict[str, str]:
        return {
            "text": self._truncate(getattr(publication, "text", "") or ""),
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

        variables = self._build_variables(publication)
        try:
            rendered_prompt = self.prompt_manager.render(prompt, variables)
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

        content_key = variables["text"]
        prompt_version = "1"
        try:
            prompt_version = self.prompt_manager.version(prompt)
        except Exception as exc:  # noqa: BLE001
            self.logger.debug("ProviderManager: prompt version fallback (%s)", exc)

        task = self._task_for_prompt(prompt)
        providers = self._providers_for_task(task)
        if self.rewrite_cache is not None:
            cached = self.rewrite_cache.get(
                prompt_version=prompt_version,
                prompt=rendered_prompt,
                content=content_key,
            )
            if cached is not None:
                self.cache_hits_this_run += 1
                result = replace(publication, text=cached.result_text)
                self.last_provider = "cache"
                self.last_model = cached.model or "rewrite_cache"
                self.logger.info("ProviderManager: served rewrite from cache")
                return result

        if self._budget_exhausted():
            self.logger.warning(
                "ProviderManager: LLM budget exhausted (%s calls); keeping original",
                self.llm_calls_this_run,
            )
            return publication

        if not providers:
            self.logger.info("ProviderManager: no providers available, keeping original text")
            return publication

        for name, provider, config in providers:
            if self._budget_exhausted():
                self.logger.warning(
                    "ProviderManager: LLM budget exhausted (%s calls); keeping original",
                    self.llm_calls_this_run,
                )
                return publication
            started = time.perf_counter()
            try:
                self.logger.info(
                    "ProviderManager: trying provider %s (prompt=%s task=%s)",
                    name,
                    prompt,
                    task,
                )
                self.llm_calls_this_run += 1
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
                return self._handle_provider_success(
                    publication=publication,
                    result=result,
                    name=name,
                    config=config,
                    duration=duration,
                    prompt=prompt,
                    prompt_version=prompt_version,
                    rendered_prompt=rendered_prompt,
                    content_key=content_key,
                )
            except ProviderAuthError as exc:
                self.last_duration = time.perf_counter() - started
                self._skipped_providers.add(name)
                self.logger.error(
                    "ProviderManager: provider %s auth failed, skipping for run: %s",
                    name,
                    exc,
                )
                continue
            except ProviderPermanentError as exc:
                self.last_duration = time.perf_counter() - started
                self._skipped_providers.add(name)
                self.logger.error(
                    "ProviderManager: provider %s permanent failure, skipping for run: %s",
                    name,
                    exc,
                )
                continue
            except ProviderRateLimitError as exc:
                self.last_duration = time.perf_counter() - started
                retry_after = exc.retry_after
                if (
                    retry_after is not None
                    and 0 < retry_after <= PROVIDER_RATE_LIMIT_MAX_SLEEP_SECONDS
                ):
                    sleep_for = min(retry_after, PROVIDER_RATE_LIMIT_MAX_SLEEP_SECONDS)
                    retry_result = self._retry_provider_after_rate_limit(
                        name=name,
                        provider=provider,
                        config=config,
                        publication=publication,
                        rendered_prompt=rendered_prompt,
                        prompt=prompt,
                        prompt_version=prompt_version,
                        content_key=content_key,
                        task=task,
                        sleep_for=sleep_for,
                    )
                    if retry_result is publication:
                        return publication
                    if retry_result is not None:
                        return retry_result
                else:
                    self.logger.error(
                        "ProviderManager: provider %s rate limited: %s",
                        name,
                        exc,
                    )
                continue
            except ProviderTransientError as exc:
                self.last_duration = time.perf_counter() - started
                self.logger.error(
                    "ProviderManager: provider %s transient failure: %s",
                    name,
                    exc,
                )
                continue
            except Exception as exc:  # noqa: BLE001 — fall through to next provider
                self.last_duration = time.perf_counter() - started
                self.logger.exception(
                    "ProviderManager: provider %s failed: %s",
                    name,
                    exc,
                )
                continue

        self.logger.warning("ProviderManager: all providers failed; returning original publication")
        return publication
