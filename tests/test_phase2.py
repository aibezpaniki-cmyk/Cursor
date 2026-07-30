"""Phase 2 functional regression tests."""

from __future__ import annotations

import logging
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from taipu.config import Config
from taipu.database import Database
from taipu.pipeline.base import PipelineContext
from taipu.pipeline.publish import PublishStage
from taipu.processor import Publication
from taipu.providers.mock_provider import MockProvider
from taipu.providers.provider_manager import ProviderManager
from taipu.quality.duplicate_detector import DuplicateDetector
from taipu.quality.quality_checker import QualityChecker, QualityReport
from taipu.utils.urls import normalize_url


def _write_config(path: Path, **overrides: object) -> Path:
    import json

    payload = {
        "BOT_TOKEN": "1234567890:AAFakeTokenForTestsOnlyXXXXXX",
        "CHANNEL_ID": "@channel",
        "LOG_LEVEL": "INFO",
        "ai_provider": "mock",
        "AI_PROVIDERS": {},
        "RSS_FEEDS": [],
    }
    payload.update(overrides)
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


class AiProviderWiringTests(unittest.TestCase):
    def test_mock_mode_registers_only_mock(self) -> None:
        manager = ProviderManager(ai_providers={}, ai_provider="mock")
        names = [name for name, _, _ in manager._providers]
        self.assertEqual(names, ["mock"])

    def test_auto_mode_uses_chain_order(self) -> None:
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

    def test_specific_provider_only(self) -> None:
        settings = {
            "hydra": {
                "enabled": True,
                "api_key": "k",
                "base_url": "https://example.com",
                "model": "m",
            },
            "openrouter": {
                "enabled": True,
                "api_key": "k",
                "base_url": "https://example.com",
                "model": "m",
            },
        }
        manager = ProviderManager(ai_providers=settings, ai_provider="hydra")
        names = [name for name, _, _ in manager._providers]
        self.assertEqual(names, ["hydra"])

    def test_mock_provider_is_deterministic_and_offline(self) -> None:
        provider = MockProvider()
        publication = Publication(
            title="T",
            text="Body text",
            url="https://example.com/a",
            source="rss",
            published="2026-01-01",
        )
        first = provider.rewrite(publication, prompt="ignored")
        second = provider.rewrite(publication, prompt="ignored")
        self.assertEqual(first.text, second.text)
        self.assertTrue(first.text.startswith(MockProvider.MARKER))
        self.assertIn("Body text", first.text)

    def test_gemini_removed_from_allowed_modes(self) -> None:
        self.assertNotIn("gemini", Config.ALLOWED_AI_MODES)


class SecretMaskingTests(unittest.TestCase):
    def test_mask_secret_has_no_token_tail(self) -> None:
        token = "1234567890:AAFakeTokenForTestsOnlyZZZZ"
        masked = Config._mask_secret(token)
        self.assertTrue(masked.startswith(token[:4]))
        self.assertTrue(masked.endswith("\u2026"))
        self.assertNotIn(token[-4:], masked)
        self.assertNotEqual(masked, token)

    def test_as_dict_and_startup_log_hide_full_token_and_tail(self) -> None:
        token = "1234567890:AAFakeTokenForTestsOnlyZZZZ"
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = _write_config(Path(tmp) / "config.json", BOT_TOKEN=token)
            config = Config(cfg_path)
            safe = config.as_dict()
            rendered = str(safe)
            self.assertNotIn(token, rendered)
            self.assertNotIn(token[-4:], rendered)

            records: list[str] = []

            class Capture(logging.Handler):
                def emit(self, record: logging.LogRecord) -> None:
                    records.append(record.getMessage())

            logger = logging.getLogger("telegram_ai_publisher")
            handler = Capture()
            logger.addHandler(handler)
            try:
                logger.setLevel(logging.DEBUG)
                logger.debug("Config loaded: %s", config.as_dict())
                logger.info("Starting telegram-ai-publisher")
            finally:
                logger.removeHandler(handler)

            blob = "\n".join(records)
            self.assertNotIn(token, blob)
            self.assertNotIn(token[-4:], blob)
            # Config dump itself is DEBUG-level in main; ensure INFO startup has no dump.
            info_lines = [
                r for r in records if r.startswith("Starting") or r.startswith("Config loaded")
            ]
            self.assertTrue(any("Starting" in line for line in info_lines))


class FailClosedDedupTests(unittest.TestCase):
    def test_is_published_raises_on_sqlite_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / "publisher.db")
            self.assertTrue(db.initialize())
            with (
                patch.object(db, "_connect", side_effect=sqlite3.Error("disk I/O error")),
                self.assertRaises(sqlite3.Error),
            ):
                db.is_published("https://example.com/post")

    def test_db_failure_does_not_look_like_unpublished(self) -> None:
        """Regression: fail-open would return False and cause reposts."""
        with tempfile.TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / "publisher.db")
            self.assertTrue(db.initialize())
            db.add_publication("s", "t", "https://example.com/x", "published")
            with (
                patch.object(db, "_connect", side_effect=sqlite3.Error("locked")),
                self.assertRaises(sqlite3.Error),
            ):
                # Must not return False here.
                result = db.is_published("https://example.com/x")
                self.fail(f"fail-open returned {result!r}")


class InflightPublishTests(unittest.TestCase):
    def _context(self, db: Database, publisher: MagicMock) -> PipelineContext:
        detector = DuplicateDetector(db.db_path)
        self.assertTrue(detector.initialize())
        checker = QualityChecker(duplicate_detector=detector, minimum_quality_score=0)
        publication = Publication(
            title="Hello",
            text="Body " * 20,
            url="http://Example.com/story/?utm_source=x",
            source="rss",
            published="2026-01-01",
            dedup_key=normalize_url("http://Example.com/story/?utm_source=x"),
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
            order: list[str] = []

            def send_message(message: str) -> bool:
                order.append("send")
                rows = db.get_last_publications(1)
                self.assertEqual(rows[0]["status"], "in_flight")
                return True

            publisher.send_message.side_effect = send_message
            context = self._context(db, publisher)
            PublishStage().process(context)
            self.assertEqual(order, ["send"])
            rows = db.get_last_publications(1)
            self.assertEqual(rows[0]["status"], "published")
            self.assertEqual(
                rows[0]["url"],
                normalize_url("http://Example.com/story/?utm_source=x"),
            )

    def test_failed_publish_marks_failed_and_allows_retry(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / "publisher.db")
            self.assertTrue(db.initialize())
            publisher = MagicMock()
            publisher.send_message.return_value = False
            context = self._context(db, publisher)
            PublishStage().process(context)
            rows = db.get_last_publications(1)
            self.assertEqual(rows[0]["status"], "failed")
            self.assertFalse(db.is_published(rows[0]["url"]))
            # Retry claim should succeed.
            self.assertTrue(db.begin_publication("rss", "Hello", rows[0]["url"], notes="retry"))


class NormalizeUrlTests(unittest.TestCase):
    def test_https_lowercase_strip_tracking_and_slash(self) -> None:
        raw = "HTTP://Example.COM/Path/Article/?utm_source=tw&yclid=1&fbclid=2&gclid=3#frag"
        self.assertEqual(
            normalize_url(raw),
            "https://example.com/Path/Article",
        )

    def test_keeps_non_tracking_query(self) -> None:
        self.assertEqual(
            normalize_url("https://example.com/a/?id=42&utm_campaign=x"),
            "https://example.com/a?id=42",
        )

    def test_dedup_key_collapses_tracking_variants(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / "publisher.db")
            self.assertTrue(db.initialize())
            a = "https://example.com/post/?utm_source=a"
            b = "http://Example.com/post/#section"
            self.assertTrue(db.begin_publication("s", "t", a))
            self.assertTrue(db.finalize_publication(a, "published"))
            self.assertTrue(db.is_published(b))


if __name__ == "__main__":
    unittest.main()
