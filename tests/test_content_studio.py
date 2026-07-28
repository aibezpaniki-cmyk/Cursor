"""Unit tests for Stage 19 AI Content Studio."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from content_studio import ContentManager
from content_studio.content_calendar import ContentCalendar
from content_studio.headline_generator import HeadlineGenerator
from content_studio.image_prompt_generator import ImagePromptGenerator, SUPPORTED_ASPECT_RATIOS
from content_studio.platform_adapter import STUDIO_PLATFORMS
from content_studio.seo_optimizer import SEOOptimizer
from processor import Publication


def _publication() -> Publication:
    return Publication(
        title="OpenAI launches faster reasoning model",
        text=(
            "OpenAI announced a major update for developers. "
            "The release improves reasoning quality and reduces latency for production apps. "
            "Teams can migrate gradually using a compatibility layer and staged rollouts."
        ),
        url="https://example.com/openai-update",
        source="example",
        published="2026-07-28",
        tags=["ai", "openai"],
        metadata={"summary": "OpenAI ships a faster reasoning model for teams."},
    )


class ContentManagerTests(unittest.TestCase):
    def test_creates_all_platform_versions(self) -> None:
        manager = ContentManager()
        package = manager.adapt(_publication())
        self.assertEqual(set(package.versions.keys()), set(STUDIO_PLATFORMS))
        self.assertGreater(package.ctr_forecast, 0)
        self.assertTrue(package.headlines)
        self.assertTrue(package.calendar)

        tg = package.versions["telegram"]
        self.assertLessEqual(tg.char_count, tg.length_limit)
        self.assertTrue(tg.text)
        self.assertTrue(tg.cta)

        ig = package.versions["instagram"]
        self.assertLessEqual(ig.char_count, 2200)
        self.assertTrue(ig.hashtags)
        self.assertTrue(ig.image_prompts)
        self.assertTrue(any(p["aspect_ratio"] in {"1:1", "9:16"} for p in ig.image_prompts))

        tw = package.versions["twitter"]
        self.assertLessEqual(tw.char_count, 280)

        li = package.versions["linkedin"]
        self.assertEqual(li.style.get("tone"), "business")

    def test_metadata_attach_and_stats(self) -> None:
        manager = ContentManager()
        pub = _publication()
        payload = manager.adapt_to_metadata(pub)
        self.assertIn("content_studio", pub.metadata)
        self.assertEqual(payload["source_url"], pub.url)
        stats = manager.stats()
        self.assertEqual(stats["packages"], 1)
        self.assertEqual(stats["versions"], len(STUDIO_PLATFORMS))
        self.assertIn("ctr_forecast", stats)


class GeneratorTests(unittest.TestCase):
    def test_headlines_scored(self) -> None:
        items = HeadlineGenerator().generate(
            "AI tools for teams",
            "Companies adopt AI tooling across operations.",
            topic="ai",
        )
        self.assertGreaterEqual(len(items), 3)
        self.assertGreaterEqual(items[0].ctr_score, items[-1].ctr_score)

    def test_image_prompt_ratios(self) -> None:
        prompts = ImagePromptGenerator().generate(
            title="AI launch",
            text="A product announcement",
            topic="tech",
        )
        ratios = {item.aspect_ratio for item in prompts}
        self.assertEqual(ratios, set(SUPPORTED_ASPECT_RATIOS))

    def test_seo_bundle(self) -> None:
        seo = SEOOptimizer().optimize(
            title="OpenAI launches faster reasoning model for developers",
            text="Details about latency and migration.",
            summary="Faster reasoning model.",
            tags=["ai"],
            url="https://example.com/openai-update",
        )
        self.assertTrue(seo.title)
        self.assertTrue(seo.description)
        self.assertTrue(seo.keywords)
        self.assertTrue(seo.slug)

    def test_calendar_hours(self) -> None:
        slots = ContentCalendar().build(
            ["telegram", "instagram"],
            topic="ai",
            frequency="light",
            days=7,
        )
        self.assertEqual(len(slots), 2)
        self.assertTrue(all(item.scheduled_at for item in slots))


if __name__ == "__main__":
    unittest.main()
