"""Graceful shutdown for --loop, reconcile message_id guard, attempt budget text."""

from __future__ import annotations

import logging
import signal
import tempfile
import threading
import time
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import MagicMock

from taipu.main import run_loop_cycles
from taipu.pipeline.base import PipelineContext, PipelineStage
from taipu.pipeline.manager import PipelineManager
from taipu.publishers.base_publisher import PublicationResult, PublishPayload
from taipu.publishers.publisher_manager import PublisherManager
from taipu.publishers.queue import PublicationQueue
from taipu.publishers.retry_manager import RetryManager
from taipu.rss import RSSEntry
from taipu.shutdown import install_signal_handlers, reset_shutdown_state, shutdown_requested


@contextmanager
def _preserved_signal_handlers():
    """Save/restore SIGINT and SIGTERM handlers so the test doesn't leak state."""
    old_int = signal.getsignal(signal.SIGINT)
    old_term = signal.getsignal(signal.SIGTERM)
    try:
        yield
    finally:
        signal.signal(signal.SIGINT, old_int)
        signal.signal(signal.SIGTERM, old_term)


class _MarkStage(PipelineStage):
    name = "mark"

    def __init__(self, seen: list[str]) -> None:
        super().__init__()
        self.seen = seen

    def process(self, context: PipelineContext) -> PipelineContext:
        url = getattr(context.entry, "url", "")
        self.seen.append(url)
        return context


class _ShutdownDuringStage(PipelineStage):
    name = "shutdown"

    def __init__(self) -> None:
        super().__init__()

    def process(self, context: PipelineContext) -> PipelineContext:
        shutdown_requested.set()
        return context


class LoopShutdownTests(unittest.TestCase):
    def setUp(self) -> None:
        reset_shutdown_state()

    def tearDown(self) -> None:
        reset_shutdown_state()

    def test_shutdown_during_sleep_exits_without_traceback(self) -> None:
        calls: list[int] = []

        def once() -> int:
            calls.append(1)
            return 0

        logger = MagicMock()

        def trigger() -> None:
            time.sleep(0.05)
            shutdown_requested.set()

        threading.Thread(target=trigger, daemon=True).start()
        code = run_loop_cycles(once, interval=2.0, logger=logger)
        self.assertEqual(code, 0)
        self.assertEqual(calls, [1])

    def test_second_signal_exits_130(self) -> None:
        with _preserved_signal_handlers():
            install_signal_handlers()
            signal.raise_signal(signal.SIGINT)  # first signal: sets shutdown_requested
            self.assertTrue(shutdown_requested.is_set())
            with self.assertRaises(SystemExit) as ctx:
                signal.raise_signal(signal.SIGINT)  # second signal within window: hard exit
            self.assertEqual(ctx.exception.code, 130)

    def test_pipeline_finishes_current_item_then_stops(self) -> None:
        seen: list[str] = []
        entry1 = RSSEntry(
            title="a",
            url="https://example.com/1",
            published="",
            summary="",
            source="",
        )
        entry2 = RSSEntry(
            title="b",
            url="https://example.com/2",
            published="",
            summary="",
            source="",
        )
        context = PipelineContext(
            database=MagicMock(),
            publisher=MagicMock(),
            provider_manager=MagicMock(),
            quality_checker=MagicMock(),
            duplicate_detector=MagicMock(),
            entries=[entry1, entry2],
        )
        manager = PipelineManager(
            context,
            stages=[_ShutdownDuringStage(), _MarkStage(seen)],
        )
        manager.collect_stage = MagicMock(side_effect=lambda ctx: ctx)
        manager.run()
        self.assertEqual(seen, ["https://example.com/1"])

    def test_process_due_finishes_current_job_then_stops(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            queue = PublicationQueue(Path(tmp) / "queue.db")
            self.assertTrue(queue.initialize())
            for index in range(2):
                queue.enqueue(
                    platform="webhook",
                    content_url=f"https://example.com/{index}",
                    title=f"t{index}",
                    payload={"text": "x"},
                )

            publisher = MagicMock()
            publisher.name = "webhook"
            publisher.enabled = True
            publisher.is_ready.return_value = True
            calls = {"n": 0}

            def publish(_payload: PublishPayload) -> PublicationResult:
                calls["n"] += 1
                if calls["n"] == 1:
                    shutdown_requested.set()
                return PublicationResult(
                    status="published",
                    platform="webhook",
                    url="https://hooks.example.com",
                    published_at="2026-01-01T00:00:00+00:00",
                    duration=0.01,
                )

            publisher.publish.side_effect = publish
            manager = PublisherManager(
                queue_db_path=Path(tmp) / "queue.db",
                publishers=[publisher],
            )
            self.assertTrue(manager.initialize())
            manager.process_due(limit=10)
            self.assertEqual(calls["n"], 1)
            pending = [j for j in queue.due_jobs(limit=10)]
            self.assertEqual(len(pending), 1)


class ReconcileMessageIdTests(unittest.TestCase):
    def test_published_without_message_id_does_not_activate_next(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            queue = PublicationQueue(Path(tmp) / "q.db")
            self.assertTrue(queue.initialize())
            parent: int | None = None
            ids: list[int] = []
            for index in range(1, 3):
                job_id = queue.enqueue(
                    platform="telegram",
                    content_url="https://example.com/r",
                    title="t",
                    payload={"text": f"p{index}", "preformatted": True},
                    status="pending" if index == 1 else "waiting_part",
                    part_index=index,
                    parts_total=2,
                    parent_publication_id=parent,
                )
                if index == 1:
                    parent = job_id
                    queue.set_parent_publication_id(job_id, job_id)
                ids.append(job_id)

            queue.mark_published(ids[0], message_id=None)
            with self.assertLogs("telegram_ai_publisher", level=logging.WARNING) as logs:
                result = queue.reconcile_parts()
            self.assertEqual(result["activated"], 0)
            self.assertEqual(result["skipped_missing_message_id"], 1)
            part2 = queue.get(ids[1])
            assert part2 is not None
            self.assertEqual(part2.status, "waiting_part")
            self.assertGreaterEqual(result["stale_waiting_parts"], 1)
            self.assertTrue(
                any("without message_id" in record.getMessage() for record in logs.records)
            )


class TotalAttemptsMessageTests(unittest.TestCase):
    def test_budget_exhausted_message_not_auth_triage(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            queue = PublicationQueue(Path(tmp) / "q.db")
            self.assertTrue(queue.initialize())
            job_id = queue.enqueue(
                platform="telegram",
                content_url="https://example.com/auth",
                title="t",
                payload={"text": "x"},
                max_attempts=3,
                max_total_attempts=1,
            )
            item = queue.claim(job_id)
            assert item is not None
            from taipu.errors import AuthError

            retry = RetryManager(queue, max_attempts=3)
            status = retry.handle_failure(
                item,
                error="401 unauthorized",
                exc=AuthError("401 unauthorized"),
            )
            self.assertEqual(status, "needs_manual_review")
            final = queue.get(job_id)
            assert final is not None
            self.assertIn("lifetime attempt budget exhausted", final.last_error)
            self.assertIn("not auth/duplicate triage", final.last_error)


if __name__ == "__main__":
    unittest.main()
