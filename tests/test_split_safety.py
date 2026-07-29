"""Split safety, uncertain POST, failed_permanent, rewrite purge."""

from __future__ import annotations

import sqlite3
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import MagicMock

import requests
import requests_mock

from taipu.clients.telegram_client import (
    TELEGRAM_TEXT_LIMIT,
    TelegramPublisher,
    split_telegram_text,
)
from taipu.errors import AuthError, PublishError, SendUncertainError, TransientError
from taipu.providers.rewrite_cache import RewriteCache
from taipu.publishers.base_publisher import PublishPayload
from taipu.publishers.publisher_manager import PublisherManager
from taipu.publishers.queue import PublicationQueue
from taipu.publishers.retry_manager import RetryManager
from taipu.publishers.telegram_publisher import (
    TelegramPlatformPublisher,
    format_telegram_payload,
)


def _long_parts(n: int = 5) -> list[str]:
    """Build text that splits into exactly ``n`` Telegram parts."""
    # Prefer paragraph boundaries so split_telegram_text yields stable chunks.
    chunk = ("word " * 800).strip()
    for count in range(n, n + 4):
        text = "\n\n".join([chunk] * count)
        parts = split_telegram_text(text)
        if len(parts) == n:
            return parts
    # Fallback: force hard splits.
    forced = [("x" * TELEGRAM_TEXT_LIMIT) for _ in range(n - 1)]
    forced.append("tail")
    return forced


class SendMessageNoSplitTests(unittest.TestCase):
    def test_over_limit_is_non_retryable(self) -> None:
        client = TelegramPublisher(
            bot_token="1:tok",
            channel_id="@ch",
            min_interval_seconds=0,
        )
        with self.assertRaises(PublishError) as ctx:
            client.send_message("x" * (TELEGRAM_TEXT_LIMIT + 1))
        self.assertFalse(ctx.exception.retryable)


class QueueSplitSafetyTests(unittest.TestCase):
    def test_transient_on_part3_retries_only_remaining(self) -> None:
        parts = _long_parts(5)
        parts_total = len(parts)
        self.assertEqual(parts_total, 5)

        with tempfile.TemporaryDirectory() as tmp:
            client = TelegramPublisher(
                bot_token="1:tok",
                channel_id="@ch",
                min_interval_seconds=0,
            )
            publisher = TelegramPlatformPublisher(
                enabled=True,
                bot_token="1:tok",
                channel_id="@ch",
                client=client,
            )
            manager = PublisherManager(
                queue_db_path=Path(tmp) / "q.db",
                max_attempts=3,
                base_delay_seconds=0.01,
                publishers=[publisher],
                telegram_client=client,
            )
            self.assertTrue(manager.initialize())

            parent_id: int | None = None
            for index, part in enumerate(parts, start=1):
                status = "pending" if index == 1 else "waiting_part"
                job_id = manager.queue.enqueue(
                    platform="telegram",
                    content_url="https://example.com/split",
                    title="T",
                    payload={
                        "title": "T",
                        "text": part,
                        "url": "https://example.com/split",
                        "preformatted": True,
                        "metadata": {"preformatted": True},
                    },
                    max_attempts=3,
                    status=status,
                    part_index=index,
                    parts_total=parts_total,
                    parent_publication_id=parent_id,
                )
                if index == 1:
                    parent_id = job_id
                    manager.queue.set_parent_publication_id(job_id, job_id)

            send_url = "https://api.telegram.org/bot1:tok/sendMessage"
            with requests_mock.Mocker() as mocker:
                mocker.post(
                    send_url,
                    [
                        {"json": {"ok": True, "result": {"message_id": 1}}},
                        {"json": {"ok": True, "result": {"message_id": 2}}},
                        {
                            "status_code": 500,
                            "json": {"ok": False, "description": "internal"},
                        },
                    ],
                )
                manager.process_due(limit=10)
                first_send_count = sum(
                    1 for c in mocker.request_history if c.url.endswith("/sendMessage")
                )
                self.assertEqual(first_send_count, 3)

            jobs = manager.queue.jobs_for_content("https://example.com/split")
            statuses = {j.part_index: j.status for j in jobs}
            self.assertEqual(statuses[1], "published")
            self.assertEqual(statuses[2], "published")
            self.assertEqual(statuses[3], "retry")
            self.assertEqual(statuses[4], "waiting_part")
            self.assertEqual(statuses[5], "waiting_part")

            with manager.queue.connect() as conn:
                conn.execute("UPDATE publication_queue SET next_retry_at = '' WHERE part_index = 3")

            with requests_mock.Mocker() as mocker2:
                mocker2.post(
                    send_url,
                    [
                        {"json": {"ok": True, "result": {"message_id": 3}}},
                        {"json": {"ok": True, "result": {"message_id": 4}}},
                        {"json": {"ok": True, "result": {"message_id": 5}}},
                    ],
                )
                manager.process_due(limit=10)

                send_calls = [c for c in mocker2.request_history if c.url.endswith("/sendMessage")]
                self.assertEqual(len(send_calls), 3)
                sent_texts = [c.json()["text"] for c in send_calls]
                self.assertEqual(sent_texts, [parts[2], parts[3], parts[4]])
                self.assertNotIn(parts[0], sent_texts)
                self.assertNotIn(parts[1], sent_texts)

            jobs2 = manager.queue.jobs_for_content("https://example.com/split")
            self.assertTrue(all(j.status == "published" for j in jobs2))

    def test_9000_chars_three_queue_items_with_reply_chain(self) -> None:
        text = "word " * 1800  # ~9000
        self.assertGreater(len(text), TELEGRAM_TEXT_LIMIT)
        parts = split_telegram_text(text)
        self.assertEqual(len(parts), 3)

        with tempfile.TemporaryDirectory() as tmp:
            client = TelegramPublisher(
                bot_token="1:tok",
                channel_id="@ch",
                min_interval_seconds=0,
            )
            publisher = TelegramPlatformPublisher(
                enabled=True,
                bot_token="1:tok",
                channel_id="@ch",
                client=client,
            )
            manager = PublisherManager(
                queue_db_path=Path(tmp) / "q.db",
                max_attempts=3,
                base_delay_seconds=1,
                publishers=[publisher],
                telegram_client=client,
            )
            self.assertTrue(manager.initialize())

            publication = MagicMock()
            publication.title = "Hello"
            publication.text = text
            publication.url = "https://example.com/long"
            publication.source = "rss"
            publication.image = None
            publication.tags = []
            publication.metadata = {}

            with requests_mock.Mocker() as mocker:
                mocker.post(
                    "https://api.telegram.org/bot1:tok/sendMessage",
                    [
                        {"json": {"ok": True, "result": {"message_id": 101}}},
                        {"json": {"ok": True, "result": {"message_id": 102}}},
                        {"json": {"ok": True, "result": {"message_id": 103}}},
                    ],
                )
                results = manager.publish(publication)
                self.assertEqual(results[0].status, "published")

                jobs = manager.queue.jobs_for_content("https://example.com/long")
                self.assertEqual(len(jobs), 3)
                jobs_sorted = sorted(jobs, key=lambda j: j.part_index)
                self.assertEqual(jobs_sorted[0].reply_to_message_id, None)
                self.assertEqual(jobs_sorted[1].reply_to_message_id, 101)
                self.assertEqual(jobs_sorted[2].reply_to_message_id, 102)

                bodies = [c.json() for c in mocker.request_history]
                self.assertIsNone(bodies[0].get("reply_to_message_id"))
                self.assertEqual(bodies[1]["reply_to_message_id"], 101)
                self.assertEqual(bodies[2]["reply_to_message_id"], 102)


class UncertainPostTests(unittest.TestCase):
    def test_post_timeout_unknown_one_retry_then_manual(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            client = TelegramPublisher(
                bot_token="1:tok",
                channel_id="@ch",
                min_interval_seconds=0,
            )
            publisher = TelegramPlatformPublisher(
                enabled=True,
                bot_token="1:tok",
                channel_id="@ch",
                client=client,
            )
            manager = PublisherManager(
                queue_db_path=Path(tmp) / "q.db",
                max_attempts=5,
                base_delay_seconds=0.01,
                publishers=[publisher],
                telegram_client=client,
            )
            self.assertTrue(manager.initialize())
            job_id = manager.queue.enqueue(
                platform="telegram",
                content_url="https://example.com/u",
                title="t",
                payload={
                    "title": "t",
                    "text": "hello",
                    "url": "https://example.com/u",
                    "preformatted": True,
                    "metadata": {"preformatted": True},
                },
                max_attempts=5,
            )

            with requests_mock.Mocker() as mocker:
                mocker.post(
                    "https://api.telegram.org/bot1:tok/sendMessage",
                    exc=requests.Timeout("timed out"),
                )
                mocker.get(
                    "https://api.telegram.org/bot1:tok/getUpdates",
                    json={"ok": True, "result": []},
                )
                manager.process_due(limit=5)
                item = manager.queue.get(job_id)
                assert item is not None
                self.assertEqual(item.status, "unknown")
                self.assertEqual(item.attempts, 1)

                # Second attempt (the single allowed retry).
                with manager.queue.connect() as conn:
                    conn.execute(
                        "UPDATE publication_queue SET next_retry_at = '' WHERE id = ?",
                        (job_id,),
                    )
                manager.process_due(limit=5)
                item2 = manager.queue.get(job_id)
                assert item2 is not None
                self.assertEqual(item2.status, "needs_manual_review")
                self.assertEqual(item2.attempts, 2)

                # No further automatic pickup.
                with manager.queue.connect() as conn:
                    conn.execute(
                        "UPDATE publication_queue SET next_retry_at = '' WHERE id = ?",
                        (job_id,),
                    )
                due = manager.queue.due_jobs()
                self.assertEqual(due, [])

    def test_get_timeout_is_transient(self) -> None:
        client = TelegramPublisher(
            bot_token="1:tok",
            channel_id="@ch",
            min_interval_seconds=0,
        )
        with requests_mock.Mocker() as mocker:
            mocker.get(
                "https://api.telegram.org/bot1:tok/getMe",
                exc=requests.Timeout("get timed out"),
            )
            with self.assertRaises(TransientError):
                client._get("getMe")

        with requests_mock.Mocker() as mocker:
            mocker.post(
                "https://api.telegram.org/bot1:tok/sendMessage",
                exc=requests.Timeout("post timed out"),
            )
            with self.assertRaises(SendUncertainError) as ctx:
                client.send_message("hi")
            self.assertTrue(ctx.exception.uncertain)
            self.assertTrue(ctx.exception.retryable)


class FailedPermanentQueueTests(unittest.TestCase):
    def test_auth_failed_permanent_not_drained(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            queue = PublicationQueue(Path(tmp) / "q.db")
            self.assertTrue(queue.initialize())
            job_id = queue.enqueue(
                platform="telegram",
                content_url="https://example.com/auth",
                title="t",
                payload={"title": "t", "text": "b", "url": "https://example.com/auth"},
                max_attempts=3,
            )
            item = queue.claim(job_id)
            assert item is not None
            retry = RetryManager(queue, max_attempts=3, base_delay_seconds=1)
            status = retry.handle_failure(item, error="nope", exc=AuthError("bad"))
            self.assertEqual(status, "failed_permanent")
            drained = queue.drain_retries()
            self.assertEqual(drained, [])
            refreshed = queue.get(job_id)
            assert refreshed is not None
            self.assertEqual(refreshed.status, "failed_permanent")

    def test_three_timeouts_failed_is_drainable(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            queue = PublicationQueue(Path(tmp) / "q.db")
            self.assertTrue(queue.initialize())
            job_id = queue.enqueue(
                platform="webhook",
                content_url="https://example.com/t",
                title="t",
                payload={"title": "t", "text": "b", "url": "https://example.com/t"},
                max_attempts=3,
            )
            retry = RetryManager(queue, max_attempts=3, base_delay_seconds=0.01)
            # Three TransientError-style failures (not uncertain).
            for _ in range(3):
                item = queue.claim(job_id)
                assert item is not None
                status = retry.handle_failure(
                    item,
                    error="timeout-ish",
                    exc=TransientError("server timeout"),
                )
            self.assertEqual(status, "failed")
            drained = queue.drain_retries()
            self.assertEqual(len(drained), 1)
            self.assertEqual(drained[0].status, "pending")
            self.assertEqual(drained[0].attempts, 0)


class RewritePurgeTests(unittest.TestCase):
    def test_purge_expired_deletes_row(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "c.db"
            cache = RewriteCache(path, ttl_hours=24)
            cache.set(
                model="m",
                prompt_version="v",
                prompt="p",
                content="c",
                result_text="x",
            )
            old = (datetime.now(UTC) - timedelta(hours=48)).isoformat()
            conn = sqlite3.connect(path)
            conn.execute("UPDATE rewrite_cache SET created_at = ?", (old,))
            conn.commit()
            count_before = conn.execute("SELECT COUNT(*) FROM rewrite_cache").fetchone()[0]
            conn.close()
            self.assertEqual(count_before, 1)

            deleted = cache.purge_expired()
            self.assertEqual(deleted, 1)
            conn = sqlite3.connect(path)
            count_after = conn.execute("SELECT COUNT(*) FROM rewrite_cache").fetchone()[0]
            conn.close()
            self.assertEqual(count_after, 0)


class FormatHelperTests(unittest.TestCase):
    def test_format_helper(self) -> None:
        msg = format_telegram_payload(
            PublishPayload(title="T", text="Body", url="https://example.com")
        )
        self.assertIn("T", msg)
        self.assertIn("Body", msg)


if __name__ == "__main__":
    unittest.main()
