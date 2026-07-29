"""MemoryManager — orchestrate long-term memory updates."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from taipu.logger import get_memory_logger
from taipu.memory.db import MemoryDatabase
from taipu.memory.entity_resolver import EntityResolver
from taipu.memory.entity_store import EntityStore
from taipu.memory.fact_memory import FactMemory
from taipu.memory.knowledge_graph import KnowledgeGraph
from taipu.memory.memory_cache import MemoryCache
from taipu.memory.models import MemoryContext, MemoryReport, ResearchReport
from taipu.memory.publication_memory import PublicationMemory
from taipu.memory.relation_store import RelationStore
from taipu.memory.similarity_engine import SimilarityEngine
from taipu.memory.topic_memory import TopicMemory
from taipu.paths import resolve_project_root


class MemoryManager:
    """
    Accept a ``ResearchReport``, update SQLite memory / knowledge graph,
    and return a ``MemoryReport`` plus ``MemoryContext`` for rewrite.
    """

    def __init__(self, db_path: str | Path | None = None) -> None:
        if db_path is None:
            db_path = resolve_project_root() / "data" / "memory.db"
        self.database = MemoryDatabase(db_path)
        self.entity_store = EntityStore(self.database)
        self.relation_store = RelationStore(self.database)
        self.fact_memory = FactMemory(self.database)
        self.topic_memory = TopicMemory(self.database)
        self.publication_memory = PublicationMemory(self.database)
        self.entity_resolver = EntityResolver(self.entity_store)
        self.knowledge_graph = KnowledgeGraph(self.entity_store, self.relation_store)
        self.similarity_engine = SimilarityEngine(
            self.publication_memory,
            self.topic_memory,
        )
        self.cache: MemoryCache[Any] = MemoryCache()
        self.logger = get_memory_logger()
        self._ready = False

    def initialize(self) -> bool:
        ok = self.database.initialize()
        if ok:
            self.entity_resolver.seed_aliases()
            self._ready = True
        return ok

    def process(self, report: ResearchReport) -> tuple[MemoryReport, MemoryContext]:
        """
        Update memory from research and build rewrite context.

        Steps:
        - resolve / upsert entities
        - update knowledge graph relations
        - upsert facts / topics / keywords / publication
        - find similar publications and duplicates
        """
        if not self._ready:
            self.initialize()

        memory_report = MemoryReport()
        blob = f"{report.title}\n{report.content}"

        entities = self.entity_resolver.resolve_mentions(
            blob,
            keywords=report.keywords,
        )
        memory_report.entities_updated = len(entities)
        # Approximate new entities: mentions == 1 after upsert of brand-new rows is hard;
        # count via created flags by re-checking first_seen == last_seen and mentions == 1
        memory_report.new_entities = sum(1 for item in entities if item.mentions <= 1)

        relations = self.knowledge_graph.update_from_entities(entities, text=blob)
        memory_report.relations_created = len(relations)

        facts_added = 0
        for fact_text in self.fact_memory.extract_candidates(report.content):
            _, created = self.fact_memory.upsert(
                fact_text,
                source=report.url,
                confidence=0.55,
            )
            if created:
                facts_added += 1
        memory_report.facts_added = facts_added

        _, topic_created = self.topic_memory.upsert_topic(report.topic or "Другое")
        keywords_updated = self.topic_memory.upsert_keywords(
            report.keywords,
            topic=report.topic or "",
        )
        memory_report.topics_updated = 1 if topic_created else 1
        memory_report.keywords_updated = keywords_updated

        similar = self.similarity_engine.similar_publications(
            url=report.url,
            title=report.title,
            content=report.content,
            topic=report.topic,
            limit=5,
        )
        duplicates = self.similarity_engine.find_duplicates(
            url=report.url,
            title=report.title,
            content=report.content,
        )
        memory_report.similar_publications = len(similar)
        memory_report.duplicates_found = len(duplicates)

        self.publication_memory.upsert(
            url=report.url,
            title=report.title,
            published_at=report.published_at,
            quality_score=report.quality_score,
            provider=report.provider,
            topic=report.topic,
            entity_count=len(entities),
            content=report.content,
        )

        related_facts = self.fact_memory.related_to(
            [item.canonical_name for item in entities] + report.keywords,
            limit=8,
        )
        graph_context = self.knowledge_graph.context_for(entities, limit=20)

        context = MemoryContext(
            research_report=report.to_dict(),
            similar_publications=[item.to_dict() for item in similar],
            related_facts=[item.to_dict() for item in related_facts],
            knowledge_graph_context=graph_context,
            memory_report=memory_report.to_dict(),
            entities=[item.to_dict() for item in entities],
        )

        self.logger.info(
            "MemoryManager: url=%s report=%s",
            report.url,
            memory_report.to_dict(),
        )
        return memory_report, context

    def stats(self) -> dict[str, Any]:
        """Aggregate memory database growth stats for analytics."""
        return {
            "entities": self.entity_store.count(),
            "relations": self.relation_store.count(),
            "facts": self.fact_memory.count(),
            "topics": self.topic_memory.count(),
            "publications": self.publication_memory.count(),
            "cache": self.cache.stats(),
        }
