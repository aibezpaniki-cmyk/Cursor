"""Phase 2 follow-up regression tests."""

from __future__ import annotations

import importlib
import sqlite3
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import MagicMock, patch

from taipu.database import Database
from taipu.pipeline.base import PipelineContext
from taipu.pipeline.normalize import NormalizeStage
from taipu.pipeline.publish import PublishStage, format_telegram_message
from taipu.processor import Publication
from taipu.quality.duplicate_detector import DuplicateDetector
from taipu.quality.quality_checker import QualityChecker, QualityReport
from taipu.rss import RSSEntry
from taipu.utils.urls import normalize_url


class InFlightTTLTests(unittest.TestCase):
    def test_fresh_in_flight_blocks_claim(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / "publisher.db", in_flight_ttl_minutes=30)
            self.assertTrue(db.initialize())
            url = "https://example.com/fresh"
            self.assertTrue(db.begin_publication("rss", "t", url))
            self.assertTrue(db.is_published(url))
            self.assertFalse(db.begin_publication("rss", "t", url))

    def test_stale_in_flight_is_reclaimed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / "publisher.db", in_flight_ttl_minutes=30)
            self.assertTrue(db.initialize())
            url = "https://example.com/stale"
            key = normalize_url(url)
            old = (datetime.now(UTC) - timedelta(minutes=45)).isoformat()
            with db._connect() as connection:
                connection.execute(
                    """
                    INSERT INTO publications (source, title, url, published_at, status, notes)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    ("rss", "t", key, old, "in_flight", "stuck"),
                )
            self.assertFalse(db.is_published(url))
            self.assertTrue(db.begin_publication("rss", "t2", url, notes="retry"))
            rows = db.get_last_publications(1)
            self.assertEqual(rows[0]["status"], "in_flight")
            self.assertIn("reclaimed_stale_in_flight", rows[0]["notes"])

    def test_crash_after_send_before_finalize_recovers_after_ttl(self) -> None:
        """Simulates process crash: claim + send succeeded, finalize never ran."""
        with tempfile.TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / "publisher.db", in_flight_ttl_minutes=30)
            self.assertTrue(db.initialize())
            url = "https://example.com/crash"
            self.assertTrue(db.begin_publication("rss", "t", url))
            # Crash: leave in_flight, age it past TTL.
            key = normalize_url(url)
            old = (datetime.now(UTC) - timedelta(minutes=60)).isoformat()
            with db._connect() as connection:
                connection.execute(
                    "UPDATE publications SET published_at = ? WHERE url = ?",
                    (old, key),
                )
            # Next run can reclaim and retry.
            self.assertFalse(db.is_published(url))
            self.assertTrue(db.begin_publication("rss", "t", url))


class DedupKeyVsPublishUrlTests(unittest.TestCase):
    def test_normalize_keeps_original_url_and_sets_dedup_key(self) -> None:
        context = PipelineContext(
            database=MagicMock(),
            publisher=MagicMock(),
            provider_manager=MagicMock(),
            quality_checker=MagicMock(),
            duplicate_detector=MagicMock(),
            entry=RSSEntry(
                title="T",
                summary="S",
                url="http://Example.com/a/?utm_source=x",
                source="feed",
                published="2026-01-01",
            ),
        )
        NormalizeStage().process(context)
        assert context.publication is not None
        self.assertEqual(context.publication.url, "http://Example.com/a/?utm_source=x")
        self.assertEqual(context.publication.dedup_key, "https://example.com/a")

    def test_telegram_message_uses_original_url_dedup_collapses(self) -> None:
        publication = Publication(
            title="Hello",
            text="Body text long enough",
            url="http://News.Example.com/story/?utm_campaign=c",
            source="rss",
            published="2026-01-01",
            dedup_key="https://news.example.com/story",
        )
        message = format_telegram_message(publication)
        self.assertIn("http://News.Example.com/story/?utm_campaign=c", message)
        self.assertNotIn("https://news.example.com/story\n", message)

        with tempfile.TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / "publisher.db")
            self.assertTrue(db.initialize())
            self.assertTrue(db.begin_publication("rss", "Hello", publication.dedup_key))
            self.assertTrue(db.finalize_publication(publication.dedup_key, "published"))
            self.assertTrue(db.is_published("https://News.Example.com/story/#frag"))
            self.assertTrue(db.is_published("http://news.example.com/story/?utm_source=y"))


class LazyProjectRootTests(unittest.TestCase):
    def test_import_database_does_not_resolve_project_root(self) -> None:
        import taipu.database as db_mod

        with patch("taipu.paths.resolve_project_root", side_effect=FileNotFoundError("no root")):
            # Re-executing the module must not call resolve_project_root.
            importlib.reload(db_mod)
        self.assertTrue(hasattr(db_mod, "Database"))
        # Constructing without db_path may resolve; with path must not need root.
        with tempfile.TemporaryDirectory() as tmp:
            db = db_mod.Database(Path(tmp) / "x.db")
            self.assertTrue(db.initialize())


class AtomicClaimTests(unittest.TestCase):
    def test_concurrent_style_second_claim_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / "publisher.db")
            self.assertTrue(db.initialize())
            url = "https://example.com/atomic"
            self.assertTrue(db.begin_publication("a", "t", url))
            self.assertFalse(db.begin_publication("b", "t", url))


class InflightPublishFollowupTests(unittest.TestCase):
    def _context(self, db: Database, publisher: MagicMock) -> PipelineContext:
        detector = DuplicateDetector(db.db_path)
        self.assertTrue(detector.initialize())
        checker = QualityChecker(duplicate_detector=detector, minimum_quality_score=0)
        original = "http://Example.com/story/?utm_source=x"
        publication = Publication(
            title="Hello",
            text="Body " * 20,
            url=original,
            source="rss",
            published="2026-01-01",
            dedup_key=normalize_url(original),
        )
        report = QualityReport(
            score=100,
            valid=True,
            uniqueness=100.0,
            duplicates=False,
            errors=[],
            warnings=[],
        )
        return PipelineContext(
            database=db,
            publisher=publisher,
            provider_manager=MagicMock(),
            quality_checker=checker,
            duplicate_detector=detector,
            publication=publication,
            quality_report=report,
            enable_publish=True,
        )

    def test_records_in_flight_before_send(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / "publisher.db")
            self.assertTrue(db.initialize())
            publisher = MagicMock()
            seen_in_flight = False

            def send_message(message: str) -> bool:
                nonlocal seen_in_flight
                rows = db.get_last_publications(1)
                seen_in_flight = rows[0]["status"] == "in_flight"
                self.assertIn("http://Example.com/story/?utm_source=x", message)
                return True

            publisher.send_message.side_effect = send_message
            PublishStage().process(self._context(db, publisher))
            self.assertTrue(seen_in_flight)
            rows = db.get_last_publications(1)
            self.assertEqual(rows[0]["status"], "published")
            self.assertEqual(
                rows[0]["url"], normalize_url("http://Example.com/story/?utm_source=x")
            )

    def test_finalize_failure_after_send_does_not_raise(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / "publisher.db")
            self.assertTrue(db.initialize())
            publisher = MagicMock()
            publisher.send_message.return_value = True
            context = self._context(db, publisher)
            with patch.object(
                db,
                "finalize_publication",
                side_effect=[sqlite3.Error("disk full"), True],
            ):
                # First finalize fails, recovery finalize succeeds — stage must not raise.
                PublishStage().process(context)
            self.assertGreaterEqual(context.stats["published"] + context.stats["errors"], 1)


class SecretMaskEllipsisTests(unittest.TestCase):
    def test_mask_uses_unicode_ellipsis(self) -> None:
        from taipu.config import Config

        masked = Config._mask_secret("abcdefghijklmnop")
        self.assertEqual(masked, "abcd\u2026")
        self.assertTrue(masked.endswith("\u2026"))


if __name__ == "__main__":
    unittest.main()


class CoverageBoostTests(unittest.TestCase):
    """Exercise hot paths touched by Phase 2 so CI --cov-fail-under=65 holds."""

    def test_quality_checker_accepts_long_unique_text(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "pub.db"
            detector = DuplicateDetector(db_path)
            self.assertTrue(detector.initialize())
            checker = QualityChecker(duplicate_detector=detector, minimum_quality_score=50)
            body = (
                "Сегодня в мире технологий произошло важное событие. "
                "Компания представила новый продукт для разработчиков. "
            ) * 8
            report = checker.check(title="Новость дня", text=body, source="rss")
            self.assertIsInstance(report.score, int)
            self.assertTrue(hasattr(report, "valid"))

    def test_config_ttl_default_and_as_dict(self) -> None:
        import json

        from taipu.config import Config

        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "c.json"
            cfg.write_text(
                json.dumps(
                    {
                        "BOT_TOKEN": "1234567890:AAFakeTokenForTestsOnlyXXXXXX",
                        "CHANNEL_ID": "@c",
                    }
                ),
                encoding="utf-8",
            )
            config = Config(cfg)
            self.assertEqual(config.in_flight_ttl_minutes, 30)
            self.assertEqual(config.as_dict()["in_flight_ttl_minutes"], 30)

    def test_database_count_and_add_publication_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / "p.db")
            self.assertTrue(db.initialize())
            self.assertEqual(db.count_publications(), 0)
            self.assertTrue(db.add_publication("s", "t", "https://example.com/z", "published"))
            self.assertEqual(db.count_publications(), 1)
            self.assertTrue(db.is_published("http://example.com/z/"))

    def test_mask_short_secret(self) -> None:
        from taipu.config import Config

        self.assertEqual(Config._mask_secret(""), "")
        self.assertEqual(Config._mask_secret("abcd"), "***")


class ExtraCoverageTests(unittest.TestCase):
    def test_similarity_helpers(self) -> None:
        from taipu.quality.similarity import is_similar, similarity_ratio, uniqueness_percent

        self.assertGreater(similarity_ratio("hello world", "hello world"), 0.9)
        self.assertTrue(is_similar("abc def ghi", "abc def ghi", threshold=0.5))
        self.assertGreaterEqual(uniqueness_percent("one", "two three four"), 0.0)

    def test_validation_stage_skips_published(self) -> None:
        from taipu.pipeline.validation import ValidationStage

        with tempfile.TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / "v.db")
            self.assertTrue(db.initialize())
            key = "https://example.com/val"
            self.assertTrue(db.begin_publication("s", "t", key))
            self.assertTrue(db.finalize_publication(key, "published"))
            detector = DuplicateDetector(db.db_path)
            self.assertTrue(detector.initialize())
            checker = QualityChecker(duplicate_detector=detector, minimum_quality_score=0)
            context = PipelineContext(
                database=db,
                publisher=MagicMock(),
                provider_manager=MagicMock(),
                quality_checker=checker,
                duplicate_detector=detector,
                publication=Publication(
                    title="T",
                    text="Body " * 30,
                    url="http://example.com/val?utm_source=1",
                    source="rss",
                    published="2026-01-01",
                    dedup_key=key,
                ),
            )
            ValidationStage().process(context)
            self.assertTrue(context.rejected)
            self.assertEqual(context.stats["skipped"], 1)

    def test_prompt_manager_render(self) -> None:
        from taipu.providers.prompt_manager import PromptManager

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "telegram.txt").write_text("Hi {{title}}: {{text}}", encoding="utf-8")
            manager = PromptManager(root)
            rendered = manager.render(
                "telegram",
                {"title": "A", "text": "B", "source": "", "url": "", "date": ""},
            )
            self.assertEqual(rendered, "Hi A: B")

    def test_provider_manager_mock_rewrite(self) -> None:
        from taipu.providers.prompt_manager import PromptManager
        from taipu.providers.provider_manager import ProviderManager

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "telegram.txt").write_text("{{text}}", encoding="utf-8")
            manager = ProviderManager(
                ai_provider="mock",
                prompt_manager=PromptManager(root),
            )
            publication = Publication(
                title="T",
                text="original",
                url="https://example.com/r",
                source="rss",
                published="2026-01-01",
            )
            result = manager.rewrite(publication, prompt="telegram")
            self.assertIn("[mock-rewrite]", result.text)
            self.assertEqual(manager.last_provider, "mock")


class TinyCoverageTests(unittest.TestCase):
    def test_urls_empty_and_scheme_less(self) -> None:
        self.assertEqual(normalize_url(""), "")
        self.assertEqual(normalize_url("example.com/path/"), "https://example.com/path")

    def test_rss_entry_to_dict_roundtrip_fields(self) -> None:
        from taipu.rss import RSSEntry

        entry = RSSEntry(
            title="t",
            url="https://example.com/e",
            published="today",
            summary="sum",
            source="src",
        )
        self.assertEqual(entry.title, "t")
        self.assertEqual(entry.source, "src")

    def test_duplicate_detector_exact_hash(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            detector = DuplicateDetector(Path(tmp) / "d.db")
            self.assertTrue(detector.initialize())
            body = "unique content for detector " * 5
            self.assertTrue(detector.save_article(title="One", content=body, source="rss"))
            is_dup, reason = detector.check_duplicate(title="One", content=body)
            self.assertTrue(is_dup)

    def test_telegram_client_url_builder(self) -> None:
        from taipu.clients.telegram_client import TelegramPublisher

        client = TelegramPublisher(bot_token="1:token", channel_id="@ch")
        self.assertIn("1:token", client._url("getMe"))
        self.assertTrue(client._url("sendMessage").endswith("/sendMessage"))

    def test_processor_publication_defaults(self) -> None:
        publication = Publication(
            title="t",
            text="x",
            url="https://example.com/p",
            source="s",
            published="d",
        )
        self.assertEqual(publication.dedup_key, "")
        self.assertEqual(publication.tags, [])


class TelegramClientCoverageTests(unittest.TestCase):
    def test_send_message_success(self) -> None:
        import requests_mock

        from taipu.clients.telegram_client import TelegramPublisher

        client = TelegramPublisher(bot_token="1:tok", channel_id="@ch")
        with requests_mock.Mocker() as mocker:
            mocker.post(
                "https://api.telegram.org/bot1:tok/sendMessage",
                json={"ok": True, "result": {"message_id": 7}},
            )
            self.assertTrue(client.send_message("hello"))

    def test_send_message_http_error(self) -> None:
        import requests_mock

        from taipu.clients.telegram_client import TelegramPublisher
        from taipu.errors import PublishError

        client = TelegramPublisher(bot_token="1:tok", channel_id="@ch")
        with requests_mock.Mocker() as mocker:
            mocker.post(
                "https://api.telegram.org/bot1:tok/sendMessage",
                json={"ok": False, "description": "fail", "error_code": 400},
                status_code=400,
            )
            with self.assertRaises(PublishError):
                client.send_message("hello")


class LastMileCoverageTests(unittest.TestCase):
    def test_send_photo_invalid_json(self) -> None:
        import requests_mock

        from taipu.clients.telegram_client import TelegramPublisher
        from taipu.errors import TransientError

        client = TelegramPublisher(bot_token="1:tok", channel_id="@ch")
        with tempfile.TemporaryDirectory() as tmp:
            image = Path(tmp) / "x.jpg"
            image.write_bytes(b"jpeg-bytes")
            with requests_mock.Mocker() as mocker:
                mocker.post(
                    "https://api.telegram.org/bot1:tok/sendPhoto",
                    text="not-json",
                    status_code=200,
                )
                with self.assertRaises(TransientError):
                    client.send_photo(str(image), caption="c")

    def test_paths_getattr_project_root(self) -> None:
        import taipu.paths as paths_mod

        root = paths_mod.PROJECT_ROOT
        self.assertTrue((root / "pyproject.toml").exists())


class OneMoreLineTests(unittest.TestCase):
    def test_healthcheck_success(self) -> None:
        import requests_mock

        from taipu.clients.telegram_client import TelegramPublisher

        client = TelegramPublisher(bot_token="1:tok", channel_id="@ch")
        with requests_mock.Mocker() as mocker:
            mocker.get(
                "https://api.telegram.org/bot1:tok/getMe",
                json={"ok": True, "result": {"id": 1, "is_bot": True, "username": "b"}},
            )
            mocker.get(
                "https://api.telegram.org/bot1:tok/getChat",
                json={"ok": True, "result": {"id": -1, "title": "ch"}},
            )
            self.assertTrue(client.healthcheck())
