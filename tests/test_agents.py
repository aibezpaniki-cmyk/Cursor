"""Smoke tests for the multi-agent layer."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from taipu.agents.context import AgentContext
from taipu.agents.research import ResearchAgent, detect_language, extract_keywords
from taipu.agents.results import AgentReport, AgentResult
from taipu.agents.seo import slugify
from taipu.clients.telegram_client import TelegramPublisher
from taipu.database import Database
from taipu.processor import Publication
from taipu.providers.provider_manager import ProviderManager
from taipu.quality.duplicate_detector import DuplicateDetector
from taipu.quality.quality_checker import QualityChecker


class AgentHelpersTest(unittest.TestCase):
    def test_detect_language_ru(self) -> None:
        self.assertEqual(detect_language("Заголовок", "Текст на русском языке"), "ru")

    def test_detect_language_en(self) -> None:
        self.assertEqual(detect_language("Headline", "English body text here"), "en")

    def test_extract_keywords(self) -> None:
        words = extract_keywords(
            "ChatGPT нейросети", "ChatGPT помогает писать тексты про нейросети"
        )
        self.assertTrue(words)
        self.assertIn("chatgpt", [w.lower() for w in words])

    def test_slugify(self) -> None:
        self.assertEqual(slugify("Hello World!"), "hello-world")
        self.assertTrue(slugify("").startswith("post"))

    def test_agent_report_summary(self) -> None:
        report = AgentReport(items_processed=1, total_duration=1.25)
        report.add(AgentResult(agent_name="A", success=True, duration=0.5))
        report.add(AgentResult(agent_name="B", success=False, duration=0.7))
        report.add(AgentResult(agent_name="C", success=True, skipped=True, duration=0.05))
        self.assertEqual(report.success_count, 1)
        self.assertEqual(report.failure_count, 1)
        self.assertEqual(report.skipped_count, 1)
        self.assertIn("ok=1", report.summary())


class ResearchAgentTest(unittest.TestCase):
    def test_research_enriches_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "t.db"
            database = Database(db_path)
            self.assertTrue(database.initialize())
            detector = DuplicateDetector(db_path=db_path)
            self.assertTrue(detector.initialize())
            quality = QualityChecker(duplicate_detector=detector)
            publisher = TelegramPublisher(bot_token="0:x", channel_id="@x")
            provider = ProviderManager(ai_providers={})
            context = AgentContext(
                database=database,
                publisher=publisher,
                provider_manager=provider,
                quality_checker=quality,
                duplicate_detector=detector,
                publication=Publication(
                    title="Новости искусственного интеллекта",
                    text="Исследователи представили новую нейросеть для обработки языка.",
                    url="https://example.com/ai",
                    source="example",
                    published="",
                ),
            )
            result = ResearchAgent().run(context)
            self.assertTrue(result.success)
            self.assertIn("topic", result.data)
            self.assertIn("language", result.data)
            self.assertIn("keywords", result.data)
            assert context.publication is not None
            self.assertIn("research", context.publication.metadata)


if __name__ == "__main__":
    unittest.main()
