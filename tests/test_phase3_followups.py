"""Phase 3 follow-ups: no POST adapter retry, 429 part retry, ETag deferral."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import requests
import requests_mock

from taipu.clients.telegram_client import TelegramPublisher, split_telegram_text
from taipu.database import Database
from taipu.errors import AuthError, RateLimitError, TransientError
from taipu.providers.rewrite_cache import RewriteCache
from taipu.rss import FeedConditionStore, RSSReader


class NoPostAdapterRetryTests(unittest.TestCase):
    def test_read_timeout_does_not_repost(self) -> None:
        client = TelegramPublisher(
            bot_token="1:tok",
            channel_id="@ch",
            min_interval_seconds=0,
        )
        with requests_mock.Mocker() as mocker:
            mocker.post(
                "https://api.telegram.org/bot1:tok/sendMessage",
                exc=requests.Timeout("read timed out"),
            )
            with self.assertRaises(TransientError):
                client.send_message("hello")
            self.assertEqual(mocker.call_count, 1)


class Partial429RetryTests(unittest.TestCase):
    def test_429_on_middle_part_does_not_resend_first(self) -> None:
        client = TelegramPublisher(
            bot_token="1:tok",
            channel_id="@ch",
            min_interval_seconds=0,
        )
        # Three short-ish paragraphs that still exceed the limit together.
        chunk = ("word " * 900).strip()
        text = f"{chunk}\n\n{chunk}\n\n{chunk}"
        parts = split_telegram_text(text)
        self.assertGreaterEqual(len(parts), 3)

        responses: list[dict] = []
        for index in range(len(parts)):
            if index == 1:
                responses.append(
                    {
                        "status_code": 429,
                        "json": {
                            "ok": False,
                            "error_code": 429,
                            "description": "Too Many Requests",
                            "parameters": {"retry_after": 1},
                        },
                    }
                )
            responses.append({"json": {"ok": True, "result": {"message_id": index + 1}}})

        with (
            requests_mock.Mocker() as mocker,
            patch("taipu.clients.telegram_client.time.sleep", return_value=None),
        ):
            mocker.post(
                "https://api.telegram.org/bot1:tok/sendMessage",
                responses,
            )
            result = client.send_message(text)
            self.assertEqual(result.message_id, 1)
            bodies = [call.json() for call in mocker.request_history]
            sent_texts = [body["text"] for body in bodies]
            # First part appears exactly once (never resent after later 429).
            self.assertEqual(sent_texts.count(parts[0]), 1)
            # Second part: 429 then success → two attempts.
            self.assertEqual(sent_texts.count(parts[1]), 2)
            # Remaining parts exactly once each.
            for later in parts[2:]:
                self.assertEqual(sent_texts.count(later), 1)
            self.assertEqual(mocker.call_count, len(parts) + 1)


class AuthWithoutJsonTests(unittest.TestCase):
    def test_403_without_json_is_auth_error(self) -> None:
        client = TelegramPublisher(
            bot_token="1:tok",
            channel_id="@ch",
            min_interval_seconds=0,
        )
        with requests_mock.Mocker() as mocker:
            mocker.post(
                "https://api.telegram.org/bot1:tok/sendMessage",
                status_code=403,
                text="forbidden",
            )
            with self.assertRaises(AuthError):
                client.send_message("hello")


class DeferredETagTests(unittest.TestCase):
    SAMPLE = """<?xml version="1.0"?>
    <rss version="2.0"><channel><title>t</title>
    <item><title>One</title><link>https://example.com/1</link>
    <pubDate>Mon, 01 Jan 2024 00:00:00 GMT</pubDate></item>
    </channel></rss>
    """

    def test_crash_before_commit_refetches_body(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = FeedConditionStore(Path(tmp) / "feed.db")
            feed = "https://feeds.example.com/rss.xml"
            with requests_mock.Mocker() as mocker:
                mocker.get(
                    feed,
                    [
                        {
                            "text": self.SAMPLE,
                            "headers": {
                                "ETag": '"v1"',
                                "Last-Modified": "Mon, 01 Jan 2024 00:00:00 GMT",
                            },
                        },
                        {
                            "text": self.SAMPLE,
                            "headers": {
                                "ETag": '"v1"',
                                "Last-Modified": "Mon, 01 Jan 2024 00:00:00 GMT",
                            },
                        },
                    ],
                )
                reader = RSSReader([feed], condition_store=store, max_items_per_run=10)
                first = reader.fetch()
                self.assertEqual(len(first), 1)
                # Simulate crash: do NOT commit_conditions.
                self.assertEqual(store.get(feed), (None, None))

                second = reader.fetch()
                self.assertEqual(len(second), 1)
                # Still no If-None-Match because nothing was committed.
                second_req = mocker.request_history[1]
                self.assertNotIn("If-None-Match", second_req.headers)

                reader.commit_conditions()
                self.assertEqual(store.get(feed)[0], '"v1"')

                mocker.get(feed, status_code=304)
                third_reader = RSSReader([feed], condition_store=store)
                third = third_reader.fetch()
                self.assertEqual(third, [])


class RoundRobinSelectTests(unittest.TestCase):
    def test_round_robin_across_feeds(self) -> None:
        feed_a = """<?xml version="1.0"?><rss version="2.0"><channel>
        <item><title>A1</title><link>https://a.example/1</link>
        <pubDate>Wed, 03 Jan 2024 00:00:00 GMT</pubDate></item>
        <item><title>A2</title><link>https://a.example/2</link>
        <pubDate>Tue, 02 Jan 2024 00:00:00 GMT</pubDate></item>
        </channel></rss>"""
        feed_b = """<?xml version="1.0"?><rss version="2.0"><channel>
        <item><title>B1</title><link>https://b.example/1</link>
        <pubDate>Thu, 04 Jan 2024 00:00:00 GMT</pubDate></item>
        <item><title>B2</title><link>https://b.example/2</link>
        <pubDate>Mon, 01 Jan 2024 00:00:00 GMT</pubDate></item>
        </channel></rss>"""
        with requests_mock.Mocker() as mocker:
            mocker.get("https://feeds.example.com/a.xml", text=feed_a)
            mocker.get("https://feeds.example.com/b.xml", text=feed_b)
            reader = RSSReader(
                [
                    "https://feeds.example.com/a.xml",
                    "https://feeds.example.com/b.xml",
                ],
                max_items_per_run=2,
                max_workers=1,
            )
            entries = reader.fetch()
            self.assertEqual(len(entries), 2)
            sources = [e.source for e in entries]
            # Round-robin: one from A, one from B (feed order).
            self.assertEqual(sources[0], "https://feeds.example.com/a.xml")
            self.assertEqual(sources[1], "https://feeds.example.com/b.xml")
            # Newest within each feed.
            self.assertEqual(entries[0].url, "https://a.example/1")
            self.assertEqual(entries[1].url, "https://b.example/1")


class FailedPermanentTests(unittest.TestCase):
    def test_failed_permanent_blocks_reclaim(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / "p.db")
            self.assertTrue(db.initialize())
            url = "https://example.com/broken"
            self.assertTrue(db.begin_publication("rss", "t", url))
            self.assertTrue(db.finalize_publication(url, "failed_permanent", notes="auth"))
            self.assertTrue(db.is_published(url))
            self.assertFalse(db.begin_publication("rss", "t2", url))


class RewriteCacheKeyTests(unittest.TestCase):
    def test_different_model_is_cache_miss(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cache = RewriteCache(Path(tmp) / "c.db", ttl_hours=24)
            cache.set(
                model="model-a",
                prompt_version="v1",
                prompt="p",
                content="body",
                result_text="out-a",
            )
            self.assertEqual(
                cache.get(
                    model="model-a",
                    prompt_version="v1",
                    prompt="p",
                    content="body",
                ),
                "out-a",
            )
            self.assertIsNone(
                cache.get(
                    model="model-b",
                    prompt_version="v1",
                    prompt="p",
                    content="body",
                )
            )

    def test_ttl_expiry(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cache = RewriteCache(Path(tmp) / "c.db", ttl_hours=0.0001)
            cache.set(
                model="m",
                prompt_version="v",
                prompt="p",
                content="c",
                result_text="x",
            )
            # Force expiry by rewriting created_at far in the past.
            import sqlite3
            from datetime import UTC, datetime, timedelta

            old = (datetime.now(UTC) - timedelta(hours=2)).isoformat()
            conn = sqlite3.connect(Path(tmp) / "c.db")
            conn.execute("UPDATE rewrite_cache SET created_at = ?", (old,))
            conn.commit()
            conn.close()
            self.assertIsNone(cache.get(model="m", prompt_version="v", prompt="p", content="c"))


class RateLimitExhaustedTests(unittest.TestCase):
    def test_429_exhausted_raises_after_part_retries(self) -> None:
        client = TelegramPublisher(
            bot_token="1:tok",
            channel_id="@ch",
            min_interval_seconds=0,
        )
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
                    "parameters": {"retry_after": 1},
                },
            )
            with self.assertRaises(RateLimitError):
                client.send_message("hello")
            # initial + 2 part retries
            self.assertEqual(mocker.call_count, 3)


if __name__ == "__main__":
    unittest.main()
