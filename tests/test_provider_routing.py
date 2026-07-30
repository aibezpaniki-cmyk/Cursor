"""Phase 4a provider routing and OpenAI-compatible provider tests."""

from __future__ import annotations

import unittest
from unittest import mock
from unittest.mock import patch

import requests_mock

from taipu.errors import ProviderAuthError, ProviderRateLimitError
from taipu.paths import PROJECT_ROOT
from taipu.processor import Publication
from taipu.providers.mock_provider import MockProvider
from taipu.providers.openai_compatible_provider import OpenAICompatibleProvider
from taipu.providers.openrouter_provider import OpenRouterProvider
from taipu.providers.provider_manager import ProviderManager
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


class OpenAICompatibleProviderTests(unittest.TestCase):
    def test_builds_request_and_parses_response(self) -> None:
        config = ProviderConfig(
            name="custom",
            api_key="secret",
            base_url="https://llm.example.com/v1",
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
