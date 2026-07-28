"""Tests for the multi-parser layer."""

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

from parsers.base_parser import ParsedArticle, ParserError
from parsers.cache import ParserCache
from parsers.html_parser import HtmlParser
from parsers.parser_manager import ParserManager
from parsers.research_manager import ResearchManager


class ParsedArticleTests(unittest.TestCase):
    def test_roundtrip(self) -> None:
        article = ParsedArticle(
            title="Hello",
            content="Body text",
            author="Ann",
            published_at="2026-01-01",
            language="en",
            url="https://example.com/a",
            images=["https://example.com/i.jpg"],
            metadata={"parser": "html"},
        )
        restored = ParsedArticle.from_dict(article.to_dict())
        self.assertEqual(restored.title, "Hello")
        self.assertEqual(restored.size, len("Hello") + len("Body text"))


class ParserCacheTests(unittest.TestCase):
    def test_set_get(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cache = ParserCache(tmp, ttl_seconds=3600)
            article = ParsedArticle(
                title="T",
                content="C",
                author="",
                published_at="",
                language="en",
                url="https://example.com/x",
            )
            cache.set(article.url, article, parser_name="html")
            hit = cache.get(article.url)
            self.assertIsNotNone(hit)
            assert hit is not None
            self.assertEqual(hit.content, "C")


class ParserManagerFallbackTests(unittest.TestCase):
    def test_fallback_to_second_parser(self) -> None:
        failing = MagicMock()
        failing.name = "firecrawl"
        failing.enabled = True
        failing.is_ready.return_value = True
        failing.parse.side_effect = ParserError("boom")

        ok = MagicMock()
        ok.name = "html"
        ok.enabled = True
        ok.is_ready.return_value = True
        ok.parse.return_value = ParsedArticle(
            title="OK",
            content="Full content here",
            author="",
            published_at="",
            language="en",
            url="https://example.com/ok",
        )

        with tempfile.TemporaryDirectory() as tmp:
            manager = ParserManager(cache_dir=tmp, parsers=[failing, ok])
            article = manager.parse("https://example.com/ok")
            self.assertEqual(article.title, "OK")
            self.assertEqual(manager.last_parser, "html")
            self.assertGreater(manager.last_size, 0)
            # second call hits cache
            again = manager.parse("https://example.com/ok")
            self.assertEqual(again.title, "OK")
            self.assertTrue(manager.last_from_cache)


class ResearchManagerTests(unittest.TestCase):
    def test_uses_only_parser_manager(self) -> None:
        parser_manager = MagicMock()
        parser_manager.parse.return_value = ParsedArticle(
            title="R",
            content="Research body",
            author="A",
            published_at="",
            language="en",
            url="https://example.com/r",
        )
        research = ResearchManager(parser_manager)
        payload = research.research("https://example.com/r")
        self.assertEqual(payload["title"], "R")
        parser_manager.parse.assert_called_once_with("https://example.com/r")
        # ResearchManager must not expose parser selection APIs
        self.assertFalse(hasattr(research, "parsers"))


class HtmlParserReadyTests(unittest.TestCase):
    def test_disabled(self) -> None:
        parser = HtmlParser(enabled=False, timeout=5)
        with self.assertRaises(ParserError):
            parser.parse("https://example.com")


if __name__ == "__main__":
    unittest.main()
