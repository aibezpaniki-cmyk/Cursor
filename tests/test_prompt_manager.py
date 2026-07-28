"""Tests for PromptManager."""

from __future__ import annotations

import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from logger import setup_logger
from providers.prompt_manager import PromptManager, PromptNotFoundError


class PromptManagerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        setup_logger("WARNING", ROOT / "logs")

    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.prompts_dir = Path(self._tmpdir.name)
        self.manager = PromptManager(self.prompts_dir)

    def tearDown(self) -> None:
        self._tmpdir.cleanup()

    def _write(self, name: str, content: str) -> Path:
        path = self.prompts_dir / f"{name}.txt"
        path.write_text(content, encoding="utf-8")
        return path

    def test_load_prompt(self) -> None:
        self._write("telegram", "Hello {{text}}")
        content = self.manager.load("telegram")
        self.assertEqual(content, "Hello {{text}}")

    def test_render_variables(self) -> None:
        self._write(
            "telegram",
            "t={{title}}; x={{text}}; s={{source}}; u={{url}}; d={{date}}",
        )
        rendered = self.manager.render(
            "telegram",
            {
                "title": "Заголовок",
                "text": "Текст",
                "source": "rss",
                "url": "https://example.com",
                "date": "2026-07-28",
            },
        )
        self.assertEqual(
            rendered,
            "t=Заголовок; x=Текст; s=rss; u=https://example.com; d=2026-07-28",
        )

    def test_missing_prompt_raises(self) -> None:
        with self.assertRaises(PromptNotFoundError) as ctx:
            self.manager.load("does-not-exist")
        self.assertIn("does-not-exist", str(ctx.exception))

    def test_caching(self) -> None:
        path = self._write("cache", "version-1")
        first = self.manager.load("cache")
        original_mtime_ns = path.stat().st_mtime_ns
        path.write_text("version-2-should-not-load", encoding="utf-8")
        os.utime(path, ns=(original_mtime_ns, original_mtime_ns))
        second = self.manager.load("cache")
        self.assertEqual(first, "version-1")
        self.assertEqual(second, "version-1")

    def test_reload_on_file_change(self) -> None:
        path = self._write("reload", "before")
        self.assertEqual(self.manager.load("reload"), "before")

        path.write_text("after", encoding="utf-8")
        now = time.time() + 1
        os.utime(path, (now, now))

        self.assertEqual(self.manager.load("reload"), "after")

    def test_project_telegram_prompt_exists(self) -> None:
        manager = PromptManager(ROOT / "prompts")
        content = manager.load("telegram")
        self.assertIn("{{text}}", content)
        self.assertIn("Telegram", content)


if __name__ == "__main__":
    unittest.main()
