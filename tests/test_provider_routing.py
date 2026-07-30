"""Phase 4a provider routing and OpenAI-compatible provider tests."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock
from unittest.mock import patch

import requests
import requests_mock

from taipu.errors import (
    ProviderAuthError,
    ProviderPermanentError,
    ProviderRateLimitError,
    ProviderTransientError,
)
from taipu.paths import PROJECT_ROOT
from taipu.processor import Publication
from taipu.providers.mock_provider import MockProvider
from taipu.providers.openai_compatible_provider import (
    OpenAICompatibleProvider,
    parse_retry_after,
)
from taipu.providers.openrouter_provider import OpenRouterProvider
from taipu.providers.provider_manager import ProviderManager
from taipu.providers.rewrite_cache import RewriteCache
from taipu.providers.settings import ProviderConfig


def _publication() -> Publication:
    return Publication(
        title="Title",
        text="Body text for rewrite",
        url="https://example.com/post",
        source="rss",
        published="2026-01-01",
    )


def _ready_legacy(name: str = "openrouter") -> dict[str, object]:
    return {
        name: {
            "enabled": True,
            "api_key": "test-key",
            "base_url": "https://example.com/v1",
            "model": "test-model",
        }
    }


class ProviderRoutingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.prompts_dir = PROJECT_ROOT / "prompts"

    def test_routing_picks_chain_per_task(self) -> None:
        settings = {
            **_ready_legacy("openrouter"),
            **_ready_legacy("hydra"),
            "routing": {
                "rewrite": ["hydra"],
                "summary": ["openrouter"],
                "title": ["mock"],
            },
        }
        manager = ProviderManager(
            ai_providers=settings,
            ai_provider="auto",
            prompts_dir=self.prompts_dir,
        )
        publication = _publication()

        with (
            patch.object(
                OpenRouterProvider,
                "rewrite",
                return_value=publication,
            ) as openrouter_mock,
            patch(
                "taipu.providers.hydra_provider.openai_chat_rewrite",
                return_value="hydra rewrite",
            ) as hydra_mock,
        ):
            manager.rewrite(publication, prompt="telegram")
            manager.rewrite(publication, prompt="summary")
            manager.rewrite(publication, prompt="title")

        hydra_mock.assert_called_once()
        openrouter_mock.assert_called_once()
        self.assertEqual(manager.last_provider, "mock")

    def test_unknown_routing_name_logged_and_skipped(self) -> None:
        settings = {
            "routing": {"rewrite": ["missing_provider", "mock"]},
        }
        with self.assertLogs("telegram_ai_publisher", level="ERROR") as logs:
            manager = ProviderManager(
                ai_providers=settings,
                ai_provider="auto",
                prompts_dir=self.prompts_dir,
            )
            result = manager.rewrite(_publication(), prompt="telegram")

        self.assertTrue(any("unknown provider missing_provider" in msg for msg in logs.output))
        self.assertTrue(str(result.text).startswith(MockProvider.MARKER))

    def test_provider_auth_error_skips_for_remainder_of_run(self) -> None:
        settings = {
            **_ready_legacy("openrouter"),
            "routing": {"rewrite": ["openrouter", "mock"]},
        }
        manager = ProviderManager(
            ai_providers=settings,
            ai_provider="auto",
            prompts_dir=self.prompts_dir,
        )
        publication = _publication()

        with patch.object(
            OpenRouterProvider,
            "rewrite",
            side_effect=ProviderAuthError("invalid key"),
        ) as openrouter_mock:
            first = manager.rewrite(publication, prompt="telegram")
            second = manager.rewrite(publication, prompt="telegram")

        self.assertEqual(openrouter_mock.call_count, 1)
        self.assertTrue(str(first.text).startswith(MockProvider.MARKER))
        self.assertTrue(str(second.text).startswith(MockProvider.MARKER))

    def test_provider_rate_limit_falls_through_to_next(self) -> None:
        settings = {
            **_ready_legacy("openrouter"),
            "routing": {"rewrite": ["openrouter", "mock"]},
        }
        manager = ProviderManager(
            ai_providers=settings,
            ai_provider="auto",
            prompts_dir=self.prompts_dir,
        )
        publication = _publication()

        with patch.object(
            OpenRouterProvider,
            "rewrite",
            side_effect=ProviderRateLimitError("slow down", retry_after=0),
        ):
            result = manager.rewrite(publication, prompt="telegram")

        self.assertTrue(str(result.text).startswith(MockProvider.MARKER))
        self.assertEqual(manager.last_provider, "mock")

    def test_rate_limit_long_retry_after_does_not_sleep_more_than_cap(self) -> None:
        settings = {
            **_ready_legacy("openrouter"),
            "routing": {"rewrite": ["openrouter", "mock"]},
        }
        manager = ProviderManager(
            ai_providers=settings,
            ai_provider="auto",
            prompts_dir=self.prompts_dir,
        )
        publication = _publication()
        sleeps: list[float] = []

        def fake_wait(seconds: float) -> bool:
            sleeps.append(seconds)
            return False

        with (
            patch.object(
                OpenRouterProvider,
                "rewrite",
                side_effect=ProviderRateLimitError("slow down", retry_after=3600),
            ),
            patch("taipu.providers.provider_manager.wait_interruptible", side_effect=fake_wait),
        ):
            result = manager.rewrite(publication, prompt="telegram")

        self.assertEqual(sleeps, [])
        self.assertTrue(str(result.text).startswith(MockProvider.MARKER))

    def test_rate_limit_short_retry_after_retries_same_provider_once(self) -> None:
        settings = {
            **_ready_legacy("openrouter"),
            "routing": {"rewrite": ["openrouter"]},
        }
        manager = ProviderManager(
            ai_providers=settings,
            ai_provider="auto",
            prompts_dir=self.prompts_dir,
        )
        publication = _publication()
        sleeps: list[float] = []
        calls = {"count": 0}

        def rewrite_side_effect(*_args: object, **_kwargs: object) -> Publication:
            calls["count"] += 1
            if calls["count"] == 1:
                raise ProviderRateLimitError("slow", retry_after=2.0)
            return publication

        with (
            patch.object(OpenRouterProvider, "rewrite", side_effect=rewrite_side_effect),
            patch(
                "taipu.providers.provider_manager.wait_interruptible",
                side_effect=lambda seconds: sleeps.append(seconds) or False,
            ),
        ):
            result = manager.rewrite(publication, prompt="telegram")

        self.assertEqual(sleeps, [2.0])
        self.assertEqual(calls["count"], 2)
        self.assertIs(result, publication)

    def test_shutdown_during_rate_limit_wait_aborts(self) -> None:
        settings = {
            **_ready_legacy("openrouter"),
            "routing": {"rewrite": ["openrouter", "mock"]},
        }
        manager = ProviderManager(
            ai_providers=settings,
            ai_provider="auto",
            prompts_dir=self.prompts_dir,
        )
        publication = _publication()
        original = publication.text

        with (
            patch.object(
                OpenRouterProvider,
                "rewrite",
                side_effect=ProviderRateLimitError("slow", retry_after=1.0),
            ),
            patch(
                "taipu.providers.provider_manager.wait_interruptible",
                return_value=True,
            ),
        ):
            result = manager.rewrite(publication, prompt="telegram")

        self.assertEqual(result.text, original)
        self.assertEqual(manager.last_provider, "")

    def test_legacy_config_without_routing_uses_chain(self) -> None:
        settings = {
            "openrouter": {
                "enabled": True,
                "api_key": "k",
                "base_url": "https://example.com",
                "model": "m",
            },
            "hydra": {
                "enabled": True,
                "api_key": "k",
                "base_url": "https://example.com",
                "model": "m",
            },
            "huggingface": {
                "enabled": True,
                "api_key": "k",
                "base_url": "https://example.com",
                "model": "m",
            },
        }
        manager = ProviderManager(ai_providers=settings, ai_provider="auto")
        names = [name for name, _, _ in manager._providers]
        self.assertEqual(names, list(ProviderManager.CHAIN))

    def test_cache_hit_after_fallback_provider_succeeds(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            prompts = Path(tmp) / "prompts"
            prompts.mkdir()
            (prompts / "telegram.txt").write_text("{{text}}", encoding="utf-8")
            cache = RewriteCache(Path(tmp) / "cache.db")
            settings = {
                "openrouter": {
                    "enabled": True,
                    "api_key": "k",
                    "base_url": "https://example.com/v1",
                    "model": "first-model",
                },
                "hydra": {
                    "enabled": True,
                    "api_key": "k",
                    "base_url": "https://example.com/v1",
                    "model": "working-model",
                },
                "routing": {"rewrite": ["openrouter", "hydra"]},
            }
            manager = ProviderManager(
                ai_providers=settings,
                ai_provider="auto",
                prompts_dir=prompts,
                rewrite_cache=cache,
            )
            publication = _publication()

            with (
                patch.object(
                    OpenRouterProvider,
                    "rewrite",
                    side_effect=ProviderTransientError("fail"),
                ),
                patch(
                    "taipu.providers.hydra_provider.openai_chat_rewrite",
                    return_value="rewritten body",
                ),
            ):
                first = manager.rewrite(publication, prompt="telegram")

            self.assertEqual(first.text, "rewritten body")
            self.assertEqual(manager.last_model, "working-model")
            self.assertEqual(manager.llm_calls_this_run, 2)

            with (
                patch.object(OpenRouterProvider, "rewrite") as openrouter_mock,
                patch(
                    "taipu.providers.hydra_provider.openai_chat_rewrite",
                ) as hydra_mock,
            ):
                second = manager.rewrite(publication, prompt="telegram")

            openrouter_mock.assert_not_called()
            hydra_mock.assert_not_called()
            self.assertEqual(second.text, "rewritten body")
            self.assertEqual(manager.cache_hits_this_run, 1)
            self.assertEqual(manager.last_model, "working-model")

    def test_llm_budget_checked_inside_provider_loop(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            prompts = Path(tmp) / "prompts"
            prompts.mkdir()
            (prompts / "telegram.txt").write_text("{{text}}", encoding="utf-8")
            settings = {
                **_ready_legacy("openrouter"),
                **_ready_legacy("hydra"),
                "routing": {"rewrite": ["openrouter", "hydra"]},
            }
            manager = ProviderManager(
                ai_providers=settings,
                ai_provider="auto",
                prompts_dir=prompts,
                max_llm_calls_per_run=1,
            )
            publication = _publication()

            with (
                patch.object(
                    OpenRouterProvider,
                    "rewrite",
                    side_effect=ProviderTransientError("fail"),
                ) as openrouter_mock,
                patch(
                    "taipu.providers.hydra_provider.openai_chat_rewrite",
                    return_value="should not run",
                ) as hydra_mock,
            ):
                result = manager.rewrite(publication, prompt="telegram")

            self.assertEqual(openrouter_mock.call_count, 1)
            hydra_mock.assert_not_called()
            self.assertEqual(result.text, publication.text)


class RegistryWarningTests(unittest.TestCase):
    def test_unknown_legacy_provider_warns(self) -> None:
        with self.assertLogs("telegram_ai_publisher", level="WARNING") as logs:
            ProviderManager(ai_providers={"gemini": {"enabled": True}})
        self.assertTrue(any("unknown legacy provider gemini" in msg for msg in logs.output))

    def test_unsupported_custom_type_warns(self) -> None:
        settings = {
            "providers": {
                "weird": {"type": "custom", "enabled": True, "api_key": "k"},
            }
        }
        with self.assertLogs("telegram_ai_publisher", level="WARNING") as logs:
            ProviderManager(ai_providers=settings)
        self.assertTrue(any("unsupported type" in msg for msg in logs.output))

    def test_not_ready_custom_provider_warns(self) -> None:
        settings = {
            "providers": {
                "custom": {
                    "type": "openai_compatible",
                    "enabled": False,
                    "base_url": "https://example.com/v1",
                    "api_key": "k",
                    "model": "m",
                }
            }
        }
        with self.assertLogs("telegram_ai_publisher", level="WARNING") as logs:
            ProviderManager(ai_providers=settings)
        self.assertTrue(
            any("skip custom (disabled or incomplete config)" in msg for msg in logs.output)
        )


class OpenAICompatibleProviderTests(unittest.TestCase):
    def test_builds_request_and_parses_response(self) -> None:
        config = ProviderConfig(
            name="custom",
            api_key="secret",
            base_url="https://llm.example.com/v1/",
            model="custom-model",
            timeout=30,
            max_tokens=512,
            temperature=0.7,
            provider_type="openai_compatible",
        )
        provider = OpenAICompatibleProvider(config)
        publication = _publication()

        with requests_mock.Mocker() as mocker:
            mocker.post(
                "https://llm.example.com/v1/chat/completions",
                json={
                    "choices": [{"message": {"content": " rewritten text "}}],
                },
            )
            result = provider.rewrite(publication, prompt="rewrite this")

        request = mocker.request_history[0]
        body = request.json()
        self.assertEqual(body["model"], "custom-model")
        self.assertEqual(body["max_tokens"], 512)
        self.assertEqual(body["temperature"], 0.7)
        self.assertEqual(body["messages"][-1]["content"], "rewrite this")
        self.assertEqual(result.text, "rewritten text")
        provider.close()

    def test_close_is_idempotent(self) -> None:
        config = ProviderConfig(
            name="custom",
            api_key="secret",
            base_url="https://llm.example.com/v1",
            model="custom-model",
        )
        provider = OpenAICompatibleProvider(config)
        close_mock = mock.MagicMock(wraps=provider._session.close)
        provider._session.close = close_mock
        provider.close()
        provider.close()
        close_mock.assert_called_once()

    def test_permanent_error_on_400(self) -> None:
        config = ProviderConfig(
            name="custom",
            api_key="secret",
            base_url="https://llm.example.com/v1",
            model="custom-model",
        )
        provider = OpenAICompatibleProvider(config)
        with requests_mock.Mocker() as mocker:
            mocker.post(
                "https://llm.example.com/v1/chat/completions",
                status_code=400,
                text="model not found",
            )
            with self.assertRaises(ProviderPermanentError):
                provider.rewrite(_publication(), prompt="x")

    def test_transient_error_on_500(self) -> None:
        config = ProviderConfig(
            name="custom",
            api_key="secret",
            base_url="https://llm.example.com/v1",
            model="custom-model",
        )
        provider = OpenAICompatibleProvider(config)
        with requests_mock.Mocker() as mocker:
            mocker.post(
                "https://llm.example.com/v1/chat/completions",
                status_code=500,
                text="boom",
            )
            with self.assertRaises(ProviderTransientError):
                provider.rewrite(_publication(), prompt="x")

    def test_malformed_response_shape_raises_transient(self) -> None:
        config = ProviderConfig(
            name="custom",
            api_key="secret",
            base_url="https://llm.example.com/v1",
            model="custom-model",
        )
        provider = OpenAICompatibleProvider(config)
        with requests_mock.Mocker() as mocker:
            mocker.post(
                "https://llm.example.com/v1/chat/completions",
                json={"choices": []},
            )
            with self.assertRaises(ProviderTransientError):
                provider.rewrite(_publication(), prompt="x")

    def test_parse_retry_after_missing_and_garbage(self) -> None:
        response = requests.Response()
        response.headers = {}
        self.assertIsNone(parse_retry_after(response))
        response.headers["Retry-After"] = "not-a-number"
        self.assertIsNone(parse_retry_after(response))
        response.headers["Retry-After"] = "3.5"
        self.assertEqual(parse_retry_after(response), 3.5)


class ProviderPermanentSkipTests(unittest.TestCase):
    def test_400_skips_provider_for_remainder_of_run(self) -> None:
        settings = {
            "providers": {
                "bad": {
                    "type": "openai_compatible",
                    "enabled": True,
                    "api_key": "secret",
                    "base_url": "https://llm.example.com/v1",
                    "model": "custom-model",
                },
                "good": {
                    "type": "openai_compatible",
                    "enabled": True,
                    "api_key": "secret",
                    "base_url": "https://llm.example.com/v1",
                    "model": "other-model",
                },
            },
            "routing": {"rewrite": ["bad", "good"]},
        }
        manager = ProviderManager(
            ai_providers=settings,
            ai_provider="auto",
            prompts_dir=PROJECT_ROOT / "prompts",
        )
        publication = _publication()
        calls = {"bad": 0, "good": 0}

        def bad_rewrite(*_args: object, **_kwargs: object) -> Publication:
            calls["bad"] += 1
            raise ProviderPermanentError("model not found")

        def good_rewrite(_pub: Publication, _prompt: str) -> Publication:
            calls["good"] += 1
            return _pub

        bad_provider = manager._registry["bad"][0]
        good_provider = manager._registry["good"][0]
        with (
            patch.object(bad_provider, "rewrite", side_effect=bad_rewrite),
            patch.object(good_provider, "rewrite", side_effect=good_rewrite),
        ):
            manager.rewrite(publication, prompt="telegram")
            manager.rewrite(publication, prompt="telegram")

        self.assertEqual(calls["bad"], 1)
        self.assertEqual(calls["good"], 2)


class ServicesProviderCloseTests(unittest.TestCase):
    def test_provider_manager_close_closes_openai_compatible_sessions(self) -> None:
        settings = {
            "providers": {
                "custom": {
                    "type": "openai_compatible",
                    "enabled": True,
                    "api_key": "secret",
                    "base_url": "https://llm.example.com/v1",
                    "model": "custom-model",
                }
            },
            "routing": {"default": ["custom"]},
        }
        manager = ProviderManager(ai_providers=settings, ai_provider="auto")
        provider = manager._registry["custom"][0]
        assert isinstance(provider, OpenAICompatibleProvider)
        close_mock = mock.MagicMock(wraps=provider._session.close)
        provider._session.close = close_mock
        manager.close()
        close_mock.assert_called_once()


if __name__ == "__main__":
    unittest.main()
