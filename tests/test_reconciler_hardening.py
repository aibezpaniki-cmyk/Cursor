"""Reconciler hardening: waiting_part repair, timeout semantics, attempt budget."""

from __future__ import annotations

import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path

import requests
import requests_mock
from urllib3.exceptions import ProtocolError

from taipu.clients.telegram_client import TelegramPublisher
from taipu.errors import SendUncertainError, TransientError
from taipu.publishers.queue import PublicationQueue
from taipu.publishers.retry_manager import RetryManager


class ReconcilePartsTests(unittest.TestCase):
    def _enqueue_chain(self, queue: PublicationQueue, *, parts: int = 3) -> list[int]:
        parent: int | None = None
        ids: list[int] = []
        for index in range(1, parts + 1):
            status = "pending" if index == 1 else "waiting_part"
            job_id = queue.enqueue(
                platform="telegram",
                content_url="https://example.com/r",
                title="t",
                payload={"text": f"part-{index}", "preformatted": True},
                status=status,
                part_index=index,
                parts_total=parts,
                parent_publication_id=parent,
            )
            if index == 1:
                parent = job_id
                queue.set_parent_publication_id(job_id, job_id)
            ids.append(job_id)
        return ids

    def test_activates_next_after_published_without_activate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            queue = PublicationQueue(Path(tmp) / "q.db")
            self.assertTrue(queue.initialize())
            ids = self._enqueue_chain(queue, parts=3)
            queue.mark_published(ids[0], message_id=101)
            # Crash simulation: part 2 still waiting_part.
            part2 = queue.get(ids[1])
            assert part2 is not None
            self.assertEqual(part2.status, "waiting_part")

            first = queue.reconcile_parts()
            self.assertEqual(first["activated"], 1)
            part2b = queue.get(ids[1])
            assert part2b is not None
            self.assertEqual(part2b.status, "pending")
            self.assertEqual(part2b.reply_to_message_id, 101)

            # Idempotent.
            second = queue.reconcile_parts()
            self.assertEqual(second["activated"], 0)

    def test_terminal_failure_cascades_waiting_tail(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            queue = PublicationQueue(Path(tmp) / "q.db")
            self.assertTrue(queue.initialize())
            ids = self._enqueue_chain(queue, parts=4)
            queue.mark_published(ids[0], message_id=1)
            queue.activate_next_part(
                parent_publication_id=ids[0],
                next_part_index=2,
                reply_to_message_id=1,
            )
            claimed = queue.claim(ids[1])
            assert claimed is not None
            queue.mark_failed_permanent(ids[1], attempts=1, error="auth")

            result = queue.reconcile_parts()
            self.assertGreaterEqual(result["cancelled"], 2)
            for job_id in ids[2:]:
                item = queue.get(job_id)
                assert item is not None
                self.assertEqual(item.status, "cancelled")
                self.assertIn("prior part 2", item.last_error)

            # Idempotent.
            again = queue.reconcile_parts()
            self.assertEqual(again["cancelled"], 0)


class TimeoutSemanticsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TelegramPublisher(
            bot_token="1:tok",
            channel_id="@ch",
            min_interval_seconds=0,
        )
        self.url = "https://api.telegram.org/bot1:tok/sendMessage"

    def test_connect_timeout_is_transient(self) -> None:
        with requests_mock.Mocker() as mocker:
            mocker.post(self.url, exc=requests.ConnectTimeout("connect"))
            with self.assertRaises(TransientError):
                self.client.send_message("hi")

    def test_read_timeout_is_uncertain(self) -> None:
        with requests_mock.Mocker() as mocker:
            mocker.post(self.url, exc=requests.ReadTimeout("read"))
            with self.assertRaises(SendUncertainError) as ctx:
                self.client.send_message("hi")
            self.assertTrue(ctx.exception.uncertain)

    def test_dns_connection_error_is_transient(self) -> None:
        with requests_mock.Mocker() as mocker:
            mocker.post(self.url, exc=requests.ConnectionError("Name or service not known"))
            with self.assertRaises(TransientError):
                self.client.send_message("hi")

    def test_refused_connection_error_is_transient(self) -> None:
        with requests_mock.Mocker() as mocker:
            mocker.post(self.url, exc=requests.ConnectionError("Connection refused"))
            with self.assertRaises(TransientError):
                self.client.send_message("hi")

    def test_chunked_encoding_is_uncertain(self) -> None:
        with requests_mock.Mocker() as mocker:
            mocker.post(
                self.url,
                exc=requests.exceptions.ChunkedEncodingError("chunk truncated"),
            )
            with self.assertRaises(SendUncertainError):
                self.client.send_message("hi")

    def test_protocol_error_wrapped_is_uncertain(self) -> None:
        wrapped = requests.ConnectionError(ProtocolError("Connection aborted."))
        with requests_mock.Mocker() as mocker:
            mocker.post(self.url, exc=wrapped)
            with self.assertRaises(SendUncertainError):
                self.client.send_message("hi")


class TotalAttemptsBudgetTests(unittest.TestCase):
    def test_drain_resets_attempts_only_until_budget(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            queue = PublicationQueue(Path(tmp) / "q.db")
            self.assertTrue(queue.initialize())
            job_id = queue.enqueue(
                platform="webhook",
                content_url="https://example.com/b",
                title="t",
                payload={"text": "x"},
                max_attempts=2,
                max_total_attempts=3,
            )
            retry = RetryManager(queue, max_attempts=2, base_delay_seconds=0.01)
            # Exhaust cycle attempts → failed (total_attempts=2).
            for _ in range(2):
                item = queue.claim(job_id)
                assert item is not None
                retry.handle_failure(item, error="boom", retryable=True)
            item = queue.get(job_id)
            assert item is not None
            self.assertEqual(item.status, "failed")
            self.assertEqual(item.total_attempts, 2)

            drained = queue.drain_retries()
            self.assertEqual(len(drained), 1)
            self.assertEqual(drained[0].attempts, 0)
            self.assertEqual(drained[0].total_attempts, 2)

            # One more failure → total_attempts=3 → needs_manual_review.
            item = queue.claim(job_id)
            assert item is not None
            status = retry.handle_failure(item, error="boom2", retryable=True)
            self.assertEqual(status, "needs_manual_review")
            final = queue.get(job_id)
            assert final is not None
            self.assertEqual(final.status, "needs_manual_review")
            self.assertEqual(queue.drain_retries(), [])


class NotesAndStatsTests(unittest.TestCase):
    def test_partial_notes_not_last_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            queue = PublicationQueue(Path(tmp) / "q.db")
            self.assertTrue(queue.initialize())
            job_id = queue.enqueue(
                platform="telegram",
                content_url="https://example.com/n",
                title="t",
                payload={"text": "x"},
            )
            queue.mark_published(job_id, message_id=1)
            queue.mark_partially_published(job_id, parts_done=2, parts_total=5)
            item = queue.get(job_id)
            assert item is not None
            self.assertEqual(item.status, "published")
            self.assertEqual(item.notes, "parts_published=2/5")
            self.assertEqual(item.last_error, "")

    def test_platform_stats_includes_new_statuses(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            queue = PublicationQueue(Path(tmp) / "q.db")
            self.assertTrue(queue.initialize())
            job_id = queue.enqueue(
                platform="telegram",
                content_url="https://example.com/s",
                title="t",
                payload={"text": "x"},
            )
            queue.mark_failed_permanent(job_id, attempts=1, error="auth")
            stats = queue.platform_stats()
            bucket = stats["platforms"]["telegram"]
            self.assertIn("failed_permanent", bucket)
            self.assertEqual(bucket["failed_permanent"], 1)
            self.assertIn("stale_waiting_parts", stats)

    def test_stale_waiting_parts_metric(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            queue = PublicationQueue(Path(tmp) / "q.db")
            self.assertTrue(queue.initialize())
            job_id = queue.enqueue(
                platform="telegram",
                content_url="https://example.com/w",
                title="t",
                payload={"text": "x"},
                status="waiting_part",
                part_index=2,
                parts_total=2,
            )
            old = (datetime.now(UTC) - timedelta(hours=3)).isoformat()
            with queue.connect() as conn:
                conn.execute(
                    "UPDATE publication_queue SET updated_at = ? WHERE id = ?",
                    (old, job_id),
                )
            self.assertEqual(queue.stale_waiting_parts(hours=1), 1)
            result = queue.reconcile_parts()
            self.assertEqual(result["stale_waiting_parts"], 1)


class UncertainDocBehaviorTests(unittest.TestCase):
    def test_high_attempts_skip_unknown_retry(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            queue = PublicationQueue(Path(tmp) / "q.db")
            self.assertTrue(queue.initialize())
            job_id = queue.enqueue(
                platform="telegram",
                content_url="https://example.com/u",
                title="t",
                payload={"text": "x"},
                max_attempts=5,
            )
            with queue.connect() as conn:
                conn.execute(
                    "UPDATE publication_queue SET attempts = 2, total_attempts = 2 WHERE id = ?",
                    (job_id,),
                )
            item = queue.claim(job_id)
            assert item is not None
            retry = RetryManager(queue, max_attempts=5, base_delay_seconds=1)
            status = retry.handle_failure(
                item,
                error="timeout",
                exc=SendUncertainError("read timeout"),
            )
            self.assertEqual(status, "needs_manual_review")


if __name__ == "__main__":
    unittest.main()
