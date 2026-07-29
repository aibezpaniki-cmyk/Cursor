"""MemoryAgent — update long-term memory between Research and Rewrite."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from tap.agents.base import BaseAgent
from tap.agents.context import AgentContext
from tap.agents.results import AgentResult
from tap.memory.models import ResearchReport

if TYPE_CHECKING:
    from tap.memory.memory_manager import MemoryManager


class MemoryAgent(BaseAgent):
    """
    Feed ``ResearchReport`` into ``MemoryManager`` and attach
    ``MemoryContext`` for RewriteAgent.
    """

    name = "MemoryAgent"

    def __init__(self, memory_manager: MemoryManager | None = None) -> None:
        super().__init__()
        self.memory_manager = memory_manager

    def validate(self, context: AgentContext) -> bool:
        if context.publication is None:
            return False
        manager = context.memory_manager or self.memory_manager
        return manager is not None

    def run(self, context: AgentContext) -> AgentResult:
        publication = context.publication
        assert publication is not None
        manager = context.memory_manager or self.memory_manager
        assert manager is not None

        report = ResearchReport.from_context(
            url=publication.url,
            title=publication.title,
            content=publication.text or "",
            research=context.research,
            provider=str(context.extras.get("ai_provider", "") or ""),
            quality_score=float(
                getattr(context.quality_report, "score", 0) or 0
            ),
            metadata=dict(publication.metadata or {}),
        )
        memory_report, memory_context = manager.process(report)

        context.research_report = report.to_dict()
        context.memory_context = memory_context.to_dict()
        context.similar_publications = list(memory_context.similar_publications)
        context.related_facts = list(memory_context.related_facts)
        context.knowledge_graph_context = list(memory_context.knowledge_graph_context)
        context.memory_report = memory_report.to_dict()
        context.extras["memory_report"] = memory_report.to_dict()
        context.extras["memory_context"] = memory_context.to_dict()
        context.extras["memory_brief"] = memory_context.brief()

        metadata = dict(publication.metadata or {})
        metadata["memory"] = {
            "report": memory_report.to_dict(),
            "brief": memory_context.brief(),
            "similar_publications": memory_context.similar_publications,
            "related_facts": memory_context.related_facts,
            "knowledge_graph_context": memory_context.knowledge_graph_context,
            "research_report": report.to_dict(),
        }
        context.publication = replace(publication, metadata=metadata)

        self.agents_logger.info(
            "MemoryAgent: entities_updated=%s new_entities=%s relations=%s "
            "facts=%s duplicates=%s similar=%s url=%s",
            memory_report.entities_updated,
            memory_report.new_entities,
            memory_report.relations_created,
            memory_report.facts_added,
            memory_report.duplicates_found,
            memory_report.similar_publications,
            publication.url,
        )
        return self._ok(
            message="memory updated",
            data=memory_report.to_dict(),
        )
