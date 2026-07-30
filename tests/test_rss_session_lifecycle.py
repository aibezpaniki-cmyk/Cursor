"""RSS HTTP session lifecycle across --loop cycles."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock
from unittest.mock import patch

import requests_mock

from taipu import main as main_module
from taipu.main import BootstrapError, build_analytics, build_runtime
from taipu.pipeline.base import PipelineContext
from taipu.pipeline.collect import CollectStage
from taipu.rss import FeedConditionStore, RSSReader


class RSSSessionLifecycleTests(unittest.TestCase):
    SAMPLE = """<?xml version="1.0"?>
    <rss version="2.0"><channel><title>t</title>
    <item><title>One</title><link>https://example.com/1</link>
    <pubDate>Mon, 01 Jan 2024 00:00:00 GMT</pubDate></item>
    </channel></rss>
    """

    def _feeds(self, count: int) -> list[str]:
        return [f"https://feeds.example.com/feed{i}.xml" for i in range(count)]

    def test_three_cycles_reuse_at_most_max_workers_sessions(self) -> None:
        feeds = self._feeds(5)
        max_workers = 5

        with tempfile.TemporaryDirectory() as tmp:
            store = FeedConditionStore(Path(tmp) / "feed.db")
            reader = RSSReader(
                feeds,
                max_workers=max_workers,
                max_items_per_run=10,
                condition_store=store,
            )
            max_sessions = 0
            with requests_mock.Mocker() as mocker:
                for feed in feeds:
                    mocker.get(feed, text=self.SAMPLE)
                for _ in range(3):
                    entries = reader.fetch()
                    self.assertEqual(len(entries), 5)
                    max_sessions = max(max_sessions, len(reader._sessions))
            reader.close()

        self.assertLessEqual(max_sessions, max_workers)

    def test_close_closes_every_registered_session(self) -> None:
        feeds = self._feeds(3)
        with tempfile.TemporaryDirectory() as tmp:
            reader = RSSReader(
                feeds, max_workers=3, condition_store=FeedConditionStore(Path(tmp) / "f.db")
            )
            with requests_mock.Mocker() as mocker:
                for feed in feeds:
                    mocker.get(feed, text=self.SAMPLE)
                reader.fetch()

            registered = list(reader._sessions)
            self.assertGreaterEqual(len(registered), 1)
            close_mocks = []
            for session in registered:
                mock_close = mock.MagicMock(wraps=session.close)
                session.close = mock_close
                close_mocks.append(mock_close)
            reader.close()
            for mock_close in close_mocks:
                mock_close.assert_called_once()

    def test_close_twice_does_not_raise(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            reader = RSSReader(
                ["https://feeds.example.com/a.xml"],
                condition_store=FeedConditionStore(Path(tmp) / "f.db"),
            )
            with requests_mock.Mocker() as mocker:
                mocker.get("https://feeds.example.com/a.xml", text=self.SAMPLE)
                reader.fetch()
            reader.close()
            reader.close()

    def test_fetch_after_close_raises_and_does_not_grow_sessions(self) -> None:
        feeds = self._feeds(2)
        with tempfile.TemporaryDirectory() as tmp:
            reader = RSSReader(
                feeds,
                max_workers=2,
                condition_store=FeedConditionStore(Path(tmp) / "f.db"),
            )
            with requests_mock.Mocker() as mocker:
                for feed in feeds:
                    mocker.get(feed, text=self.SAMPLE)
                reader.fetch()
            reader.close()
            self.assertEqual(len(reader._sessions), 0)
            with self.assertRaisesRegex(RuntimeError, "RSSReader is closed"):
                reader.fetch()
            self.assertEqual(len(reader._sessions), 0)
            reader.close()  # idempotent after failed fetch

    def test_max_items_mismatch_logs_warning(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = FeedConditionStore(Path(tmp) / "feed.db")
            feed = "https://feeds.example.com/rss.xml"
            reader = RSSReader([feed], condition_store=store, max_items_per_run=5)

            def factory() -> RSSReader:
                return reader

            context = PipelineContext(
                database=mock.MagicMock(),
                publisher=mock.MagicMock(),
                provider_manager=mock.MagicMock(),
                quality_checker=mock.MagicMock(),
                duplicate_detector=mock.MagicMock(),
                rss_feeds=[feed],
                max_items_per_run=10,
                extras={"rss_reader_factory": factory},
            )
            with (
                requests_mock.Mocker() as mocker,
                self.assertLogs("telegram_ai_publisher", level="WARNING") as logs,
            ):
                mocker.get(feed, text=self.SAMPLE)
                CollectStage().run(context)
            self.assertTrue(
                any("max_items_per_run=5 differs from context=10" in msg for msg in logs.output)
            )

    def test_etag_commit_behaviour_unchanged_with_long_lived_reader(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = FeedConditionStore(Path(tmp) / "feed.db")
            feed = "https://feeds.example.com/rss.xml"
            reader = RSSReader([feed], condition_store=store, max_items_per_run=10)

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
                first = reader.fetch()
                self.assertEqual(len(first), 1)
                # Crash simulation: do NOT commit_conditions.
                self.assertEqual(store.get(feed), (None, None))

                second = reader.fetch()
                self.assertEqual(len(second), 1)
                second_req = mocker.request_history[1]
                self.assertNotIn("If-None-Match", second_req.headers)

                reader.commit_conditions()
                self.assertEqual(store.get(feed)[0], '"v1"')

                mocker.get(feed, status_code=304)
                third = reader.fetch()
                self.assertEqual(third, [])

            # CollectStage uses the same long-lived reader via factory.
            def factory() -> RSSReader:
                return reader

            context = PipelineContext(
                database=mock.MagicMock(),
                publisher=mock.MagicMock(),
                provider_manager=mock.MagicMock(),
                quality_checker=mock.MagicMock(),
                duplicate_detector=mock.MagicMock(),
                rss_feeds=[feed],
                extras={"rss_reader_factory": factory},
            )
            with requests_mock.Mocker() as mocker:
                mocker.get(feed, text=self.SAMPLE)
                CollectStage().run(context)
            self.assertIs(context.extras.get("rss_reader"), reader)


class BootstrapErrorTests(unittest.TestCase):
    def test_publisher_init_failure_closes_telegram_session(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config_dir = root / "config"
            config_dir.mkdir()
            (config_dir / "config.json").write_text(
                '{"BOT_TOKEN":"123456:token","CHANNEL_ID":"@ch","RSS_FEEDS":[],"ai_provider":"mock"}',
                encoding="utf-8",
            )

            publishers: list[main_module.TelegramPublisher] = []
            session_close_mocks: list[mock.MagicMock] = []
            original_init = main_module.TelegramPublisher.__init__

            def tracking_init(
                self: main_module.TelegramPublisher, *args: object, **kwargs: object
            ) -> None:
                original_init(self, *args, **kwargs)
                publishers.append(self)
                session_close_mocks.append(mock.MagicMock(wraps=self._session.close))
                self._session.close = session_close_mocks[-1]

            with (
                patch.dict("os.environ", {"TAIPU_HOME": str(root)}),
                patch("taipu.main.PublisherManager.initialize", return_value=False),
                patch.object(main_module.TelegramPublisher, "__init__", tracking_init),
            ):
                exit_code = main_module.main([])

            self.assertEqual(exit_code, 1)
            self.assertEqual(len(publishers), 1)
            session_close_mocks[0].assert_called_once()

    def test_build_runtime_raises_bootstrap_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config_dir = root / "config"
            config_dir.mkdir()
            (config_dir / "config.json").write_text(
                '{"BOT_TOKEN":"123456:token","CHANNEL_ID":"@ch","RSS_FEEDS":[],"ai_provider":"mock"}',
                encoding="utf-8",
            )
            with patch.dict("os.environ", {"TAIPU_HOME": str(root)}):
                from taipu.config import Config

                config = Config(root / "config" / "config.json")
                analytics = build_analytics(root, root / "data" / "publisher.db")
                with (
                    patch("taipu.main.PublisherManager.initialize", return_value=False),
                    self.assertRaises(BootstrapError),
                ):
                    build_runtime(config, analytics, root=root)


if __name__ == "__main__":
    unittest.main()
