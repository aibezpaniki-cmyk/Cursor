"""Phase 3: typed errors, Telegram limits, RSS conditional fetch, LLM budget."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import requests_mock

from taipu.clients.telegram_client import (
    TELEGRAM_TEXT_LIMIT,
    TelegramPublisher,
    split_telegram_text,
)
from taipu.database import Database
from taipu.errors import AuthError, RateLimitError, TransientError
from taipu.processor import Publication
from taipu.providers.provider_manager import ProviderManager
from taipu.providers.rewrite_cache import RewriteCache
from taipu.publishers.base_publisher import PublicationResult, PublishPayload
from taipu.publishers.queue import PublicationQueue
from taipu.publishers.retry_manager import RetryManager
from taipu.publishers.telegram_publisher import TelegramPlatformPublisher
from taipu.rss import FeedConditionStore, RSSReader


class SplitTelegramTextTests(unittest.TestCase):
    def test_short_text_unchanged(self) -> None:
        self.assertEqual(split_telegram_text("hello"), ["hello"])

    def test_splits_9000_chars(self) -> None:
        text = "word " * 1800  # ~9000 chars
        self.assertGreater(len(text), TELEGRAM_TEXT_LIMIT)
        parts = split_telegram_text(text)
        self.assertGreaterEqual(len(parts), 2)
        for part in parts:
            self.assertLessEqual(len(part), TELEGRAM_TEXT_LIMIT)
        self.assertEqual("".join(p + " " for p in parts).split(), text.split())


class TelegramTypedErrorTests(unittest.TestCase):
    def test_401_raises_auth(self) -> None:
        client = TelegramPublisher(bot_token="1:tok", channel_id="@ch")
        with requests_mock.Mocker() as mocker:
            mocker.post(
                "https://api.telegram.org/bot1:tok/sendMessage",
                status_code=401,
                json={"ok": False, "description": "unauthorized"},
            )
            with self.assertRaises(AuthError) as ctx:
                client.send_message("hello")
            self.assertFalse(ctx.exception.retryable)

    def test_429_raises_rate_limit_with_retry_after(self) -> None:
        client = TelegramPublisher(bot_token="1:tok", channel_id="@ch", min_interval_seconds=0)
        with (
            requests_mock.Mocker() as mocker,
            patch("taipu.clients.telegram_client.time.sleep", return_value=None),
        ):
            mocker.post(
                "https://api.telegram.org/bot1:tok/sendMessage",
                status_code=429,
                json={
                    "ok": False,
                    "error_code": 429,
                    "description": "Too Many Requests",
                    "parameters": {"retry_after": 7},
                },
            )
            with self.assertRaises(RateLimitError) as ctx:
                client.send_message("hello")
            self.assertTrue(ctx.exception.retryable)
            self.assertEqual(ctx.exception.retry_after, 7.0)
            self.assertEqual(mocker.call_count, 3)

    def test_500_raises_transient(self) -> None:
        client = TelegramPublisher(bot_token="1:tok", channel_id="@ch")
        with requests_mock.Mocker() as mocker:
            mocker.post(
                "https://api.telegram.org/bot1:tok/sendMessage",
                status_code=500,
                json={"ok": False, "description": "internal"},
            )
            with self.assertRaises(TransientError):
                client.send_message("hello")

    def test_bad_json_raises_transient(self) -> None:
        client = TelegramPublisher(bot_token="1:tok", channel_id="@ch")
        with requests_mock.Mocker() as mocker:
            mocker.post(
                "https://api.telegram.org/bot1:tok/sendMessage",
                text="not-json",
                status_code=200,
            )
            with self.assertRaises(TransientError):
                client.send_message("hello")

    def test_timeout_raises_transient(self) -> None:
        import requests

        client = TelegramPublisher(bot_token="1:tok", channel_id="@ch")
        with requests_mock.Mocker() as mocker:
            mocker.post(
                "https://api.telegram.org/bot1:tok/sendMessage",
                exc=requests.Timeout("timed out"),
            )
            with self.assertRaises(TransientError):
                client.send_message("hello")

    def test_long_message_split_into_multiple_posts(self) -> None:
        client = TelegramPublisher(bot_token="1:tok", channel_id="@ch", min_interval_seconds=0)
        text = ("paragraph\n\n" * 400).strip()
        self.assertGreater(len(text), TELEGRAM_TEXT_LIMIT)
        with requests_mock.Mocker() as mocker:
            mocker.post(
                "https://api.telegram.org/bot1:tok/sendMessage",
                [
                    {"json": {"ok": True, "result": {"message_id": 1}}},
                    {"json": {"ok": True, "result": {"message_id": 2}}},
                    {"json": {"ok": True, "result": {"message_id": 3}}},
                ],
            )
            result = client.send_message(text)
            self.assertEqual(result.message_id, 1)
            self.assertGreaterEqual(result.parts, 2)
            self.assertGreaterEqual(mocker.call_count, 2)

    def test_message_id_persisted_on_finalize(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / "p.db")
            self.assertTrue(db.initialize())
            url = "https://example.com/a"
            self.assertTrue(db.begin_publication("rss", "t", url))
            self.assertTrue(
                db.finalize_publication(
                    url,
                    "published",
                    notes="ok",
                    message_id=42,
                    chat_id="@ch",
                )
            )
            rows = db.get_last_publications(1)
            self.assertEqual(rows[0]["message_id"], 42)
            self.assertEqual(rows[0]["chat_id"], "@ch")


class RetryManagerTypedTests(unittest.TestCase):
    def test_non_retryable_fails_immediately(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            queue = PublicationQueue(Path(tmp) / "q.db")
            self.assertTrue(queue.initialize())
            job_id = queue.enqueue(
                platform="telegram",
                content_url="https://example.com/x",
                title="t",
                payload={"title": "t", "text": "b", "url": "https://example.com/x"},
                max_attempts=5,
            )
            item = queue.claim(job_id)
            assert item is not None
            retry = RetryManager(queue, max_attempts=5, base_delay_seconds=1)
            status = retry.handle_failure(
                item,
                error="unauthorized",
                exc=AuthError("nope"),
            )
            self.assertEqual(status, "failed")

    def test_rate_limit_uses_retry_after(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            queue = PublicationQueue(Path(tmp) / "q.db")
            self.assertTrue(queue.initialize())
            job_id = queue.enqueue(
                platform="telegram",
                content_url="https://example.com/y",
                title="t",
                payload={"title": "t", "text": "b", "url": "https://example.com/y"},
                max_attempts=3,
            )
            item = queue.claim(job_id)
            assert item is not None
            retry = RetryManager(queue, max_attempts=3, base_delay_seconds=100)
            status = retry.handle_failure(
                item,
                error="rate",
                exc=RateLimitError("slow", retry_after=2),
            )
            self.assertEqual(status, "retry")
            jobs = queue.jobs_for_content("https://example.com/y")
            self.assertEqual(jobs[-1].status, "retry")


class TelegramPlatformPublisherTests(unittest.TestCase):
    def test_publish_maps_auth_error(self) -> None:
        client = MagicMock()
        client.send_message.side_effect = AuthError("bad token")
        publisher = TelegramPlatformPublisher(
            enabled=True,
            bot_token="1:t",
            channel_id="@c",
            client=client,
        )
        result = publisher.publish(
            PublishPayload(title="T", text="body", url="https://example.com/z")
        )
        self.assertEqual(result.status, "failed")
        self.assertFalse(result.retryable)


class RSSReaderPhase3Tests(unittest.TestCase):
    SAMPLE = """<?xml version="1.0"?>
    <rss version="2.0"><channel><title>t</title>
    <item><title>One</title><link>https://example.com/1</link>
    <description>d1</description></item>
    <item><title>Two</title><link>https://example.com/2</link>
    <description>d2</description></item>
    </channel></rss>
    """

    def test_fetches_via_requests_with_user_agent(self) -> None:
        with requests_mock.Mocker() as mocker:
            mocker.get(
                "https://feeds.example.com/rss.xml",
                text=self.SAMPLE,
                headers={"ETag": '"abc"', "Last-Modified": "Wed, 01 Jan 2020 00:00:00 GMT"},
            )
            reader = RSSReader(
                ["https://feeds.example.com/rss.xml"],
                max_items_per_run=10,
            )
            entries = reader.fetch()
            self.assertEqual(len(entries), 2)
            req = mocker.request_history[0]
            self.assertIn("telegram-ai-publisher", req.headers.get("User-Agent", ""))

    def test_etag_304_returns_empty(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = FeedConditionStore(Path(tmp) / "feed.db")
            store.set(
                "https://feeds.example.com/rss.xml",
                etag='"abc"',
                last_modified="Wed, 01 Jan 2020 00:00:00 GMT",
            )
            with requests_mock.Mocker() as mocker:
                mocker.get("https://feeds.example.com/rss.xml", status_code=304)
                reader = RSSReader(
                    ["https://feeds.example.com/rss.xml"],
                    condition_store=store,
                )
                entries = reader.fetch()
                self.assertEqual(entries, [])
                req = mocker.request_history[0]
                self.assertEqual(req.headers.get("If-None-Match"), '"abc"')

    def test_max_items_per_run_truncates(self) -> None:
        with requests_mock.Mocker() as mocker:
            mocker.get("https://feeds.example.com/rss.xml", text=self.SAMPLE)
            reader = RSSReader(
                ["https://feeds.example.com/rss.xml"],
                max_items_per_run=1,
            )
            entries = reader.fetch()
            self.assertEqual(len(entries), 1)

    def test_timeout_skips_feed(self) -> None:
        import requests

        with requests_mock.Mocker() as mocker:
            mocker.get(
                "https://feeds.example.com/rss.xml",
                exc=requests.Timeout("boom"),
            )
            reader = RSSReader(["https://feeds.example.com/rss.xml"])
            entries = reader.fetch()
            self.assertEqual(entries, [])


class LLMBudgetTests(unittest.TestCase):
    def test_rewrite_cache_avoids_second_call(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cache = RewriteCache(Path(tmp) / "cache.db")
            prompts = Path(tmp) / "prompts"
            prompts.mkdir()
            (prompts / "telegram.txt").write_text("Rewrite:\n{{text}}", encoding="utf-8")

            manager = ProviderManager(
                ai_provider="mock",
                prompts_dir=prompts,
                rewrite_cache=cache,
                max_llm_calls_per_run=10,
            )
            pub = Publication(
                title="T",
                text="hello world content",
                url="https://example.com/p",
                source="s",
                published="now",
            )
            first = manager.rewrite(pub)
            self.assertEqual(manager.llm_calls_this_run, 1)
            self.assertNotEqual(first.text, "")
            second = manager.rewrite(pub)
            self.assertEqual(manager.cache_hits_this_run, 1)
            self.assertEqual(manager.llm_calls_this_run, 1)
            self.assertEqual(second.text, first.text)

    def test_max_llm_calls_skips_provider(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            prompts = Path(tmp) / "prompts"
            prompts.mkdir()
            (prompts / "telegram.txt").write_text("{{text}}", encoding="utf-8")
            manager = ProviderManager(
                ai_provider="mock",
                prompts_dir=prompts,
                max_llm_calls_per_run=0,
            )
            # max 0 means no live calls allowed when > 0 check uses >=
            # With max=0 we treat as unlimited in our code (max > 0 and calls >= max)
            # Re-read: max_llm_calls_per_run > 0 and llm_calls >= max
            # So 0 = unlimited. Test with max=1 after one call.
            manager.max_llm_calls_per_run = 1
            pub = Publication(
                title="T",
                text="unique-a",
                url="https://example.com/a",
                source="s",
                published="now",
            )
            manager.rewrite(pub)
            self.assertEqual(manager.llm_calls_this_run, 1)
            pub2 = Publication(
                title="T2",
                text="unique-b-different",
                url="https://example.com/b",
                source="s",
                published="now",
            )
            out = manager.rewrite(pub2)
            self.assertEqual(out.text, "unique-b-different")
            self.assertEqual(manager.llm_calls_this_run, 1)

    def test_max_input_chars_truncates(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            prompts = Path(tmp) / "prompts"
            prompts.mkdir()
            (prompts / "telegram.txt").write_text("{{text}}", encoding="utf-8")
            manager = ProviderManager(
                ai_provider="mock",
                prompts_dir=prompts,
                max_input_chars=20,
            )
            pub = Publication(
                title="T",
                text="x" * 100,
                url="https://example.com/c",
                source="s",
                published="now",
            )
            # MockProvider rewrites based on full publication.text, not truncated
            # variables — truncation applies to prompt variables. Verify via cache key path.
            variables = manager._build_variables(pub)
            self.assertEqual(len(variables["text"]), 20)


class PublicationResultRetryableFieldTests(unittest.TestCase):
    def test_to_dict_includes_retryable(self) -> None:
        result = PublicationResult(
            status="failed",
            platform="telegram",
            error="boom",
            retryable=False,
            message_id=None,
        )
        data = result.to_dict()
        self.assertFalse(data["retryable"])


if __name__ == "__main__":
    unittest.main()
