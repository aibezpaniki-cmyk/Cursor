"""Tests for long-term memory and knowledge graph."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from memory import MemoryManager, ResearchReport
from memory.entity_resolver import EntityResolver


class MemoryManagerTests(unittest.TestCase):
    def test_process_updates_memory(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            manager = MemoryManager(db_path=Path(tmp) / "memory.db")
            self.assertTrue(manager.initialize())
            report = ResearchReport(
                url="https://example.com/openai-gpt5",
                title="OpenAI announced GPT-5",
                content=(
                    "OpenAI announced GPT-5 and ChatGPT updates. "
                    "The company said the new model is faster. "
                    "Microsoft partners with OpenAI on Azure."
                ),
                topic="AI",
                language="en",
                keywords=["openai", "gpt", "chatgpt"],
            )
            memory_report, context = manager.process(report)
            self.assertGreaterEqual(memory_report.entities_updated, 1)
            self.assertIn("entities_updated", memory_report.to_dict())
            self.assertIsInstance(context.similar_publications, list)
            stats = manager.stats()
            self.assertGreaterEqual(stats["entities"], 1)
            self.assertGreaterEqual(stats["publications"], 1)

            # second similar article should find similarity / possible duplicate
            report2 = ResearchReport(
                url="https://example.com/openai-gpt5-copy",
                title="OpenAI announced GPT-5",
                content=(
                    "OpenAI announced GPT-5 and ChatGPT updates. "
                    "The company said the new model is faster. "
                    "Microsoft partners with OpenAI on Azure."
                ),
                topic="AI",
                language="en",
                keywords=["openai", "gpt"],
            )
            memory_report2, _ = manager.process(report2)
            self.assertGreaterEqual(memory_report2.similar_publications, 1)


class EntityResolverTests(unittest.TestCase):
    def test_openai_aliases_are_related(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            manager = MemoryManager(db_path=Path(tmp) / "memory.db")
            self.assertTrue(manager.initialize())
            resolver = EntityResolver(manager.entity_store)
            entities = resolver.resolve_mentions(
                "Open AI released ChatGPT and GPT-4, then GPT-5."
            )
            names = {item.canonical_name for item in entities}
            self.assertTrue({"OpenAI", "ChatGPT", "GPT-4", "GPT-5"} & names)
            openai = manager.entity_store.resolve_alias("Open AI")
            self.assertIsNotNone(openai)
            assert openai is not None
            self.assertEqual(openai.canonical_name, "OpenAI")


if __name__ == "__main__":
    unittest.main()
