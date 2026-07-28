"""Tests for multi-platform publishers and queue."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from publishers.base_publisher import PublicationResult, PublishPayload
from publishers.publisher_manager import PublisherManager
from publishers.queue import PublicationQueue
from publishers.retry_manager import RetryManager
from publishers.webhook_publisher import WebhookPublisher
from publishers.wordpress_publisher import WordPressPublisher
from publishers.dzen_publisher import DzenPublisher


class PublicationResultTests(unittest.TestCase):
    def test_to_dict(self) -> None:
        result = PublicationResult(
            status="published",
            platform="telegram",
            url="telegram:@channel",
            published_at="2026-01-01T00:00:00+00:00",
            duration=0.12,
        )
        data = result.to_dict()
        self.assertEqual(data["status"], "published")
        self.assertEqual(data["platform"], "telegram")


class QueueAndRetryTests(unittest.TestCase):
    def test_queue_states_and_retry(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            queue = PublicationQueue(Path(tmp) / "queue.db")
            self.assertTrue(queue.initialize())
            job_id = queue.enqueue(
                platform="webhook",
                content_url="https://example.com/a",
                title="A",
                payload={"title": "A", "text": "body", "url": "https://example.com/a"},
                max_attempts=2,
            )
            item = queue.claim(job_id)
            self.assertIsNotNone(item)
            assert item is not None
            self.assertEqual(item.status, "processing")

            retry = RetryManager(queue, max_attempts=2, base_delay_seconds=1)
            status = retry.handle_failure(item, error="boom", duration=0.1)
            self.assertEqual(status, "retry")
            jobs = queue.jobs_for_content("https://example.com/a")
            self.assertEqual(jobs[-1].status, "retry")

            item2 = queue.claim(job_id)
            self.assertIsNotNone(item2)
            assert item2 is not None
            status2 = retry.handle_failure(item2, error="boom2", duration=0.2)
            self.assertEqual(status2, "failed")


class PublisherManagerTests(unittest.TestCase):
    def test_publish_uses_ready_adapters(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ok = MagicMock()
            ok.name = "webhook"
            ok.enabled = True
            ok.is_ready.return_value = True
            ok.publish.return_value = PublicationResult(
                status="published",
                platform="webhook",
                url="https://hooks.example.com",
                published_at="2026-01-01T00:00:00+00:00",
                duration=0.05,
            )

            manager = PublisherManager(
                queue_db_path=Path(tmp) / "queue.db",
                max_attempts=2,
                base_delay_seconds=1,
                publishers=[ok],
            )
            self.assertTrue(manager.initialize())
            publication = MagicMock()
            publication.title = "Hello"
            publication.text = "Body"
            publication.url = "https://example.com/post"
            publication.source = "example"
            publication.image = None
            publication.tags = []
            publication.metadata = {"summary": "sum"}

            results = manager.publish(publication)
            self.assertTrue(manager.any_published(results))
            self.assertEqual(results[0].platform, "webhook")
            self.assertEqual(results[0].status, "published")
            stats = manager.platform_stats()
            self.assertIn("platforms", stats)


class AdapterReadyTests(unittest.TestCase):
    def test_wordpress_not_ready(self) -> None:
        publisher = WordPressPublisher(enabled=True)
        self.assertFalse(publisher.is_ready())

    def test_dzen_abstraction(self) -> None:
        publisher = DzenPublisher(enabled=True)
        result = publisher.publish(
            PublishPayload(title="t", text="c", url="https://example.com")
        )
        self.assertEqual(result.status, "failed")
        self.assertIn("not fully configured", result.error or "")

    def test_webhook_not_ready(self) -> None:
        publisher = WebhookPublisher(enabled=True, url="")
        self.assertFalse(publisher.is_ready())


if __name__ == "__main__":
    unittest.main()
