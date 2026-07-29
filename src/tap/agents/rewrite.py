"""RewriteAgent — AI rewrite via ProviderManager / PromptManager."""

from __future__ import annotations

import json
from dataclasses import replace

from tap.agents.base import BaseAgent
from tap.agents.context import AgentContext
from tap.agents.results import AgentResult


class RewriteAgent(BaseAgent):
    """
    Rewrite publication text using the ``telegram`` prompt template.

    Receives from MemoryAgent (when available):
    ResearchReport, MemoryContext, SimilarPublications, RelatedFacts,
    KnowledgeGraphContext — stored on ``AgentContext`` / publication metadata.
    """

    name = "RewriteAgent"

    def validate(self, context: AgentContext) -> bool:
        if not super().validate(context):
            return False
        return bool(context.enable_rewrite)

    def run(self, context: AgentContext) -> AgentResult:
        publication = context.publication
        assert publication is not None

        metadata = dict(publication.metadata or {})
        memory_payload = {
            "research_report": context.research_report or context.research,
            "memory_context": context.memory_context,
            "similar_publications": context.similar_publications,
            "related_facts": context.related_facts,
            "knowledge_graph_context": context.knowledge_graph_context,
            "memory_report": context.memory_report,
            "brief": str(context.extras.get("memory_brief", "") or ""),
        }
        metadata["rewrite_memory"] = memory_payload
        publication = replace(publication, metadata=metadata)
        context.publication = publication

        updated = context.provider_manager.rewrite(publication, prompt="telegram")
        context.publication = updated

        manager = context.provider_manager
        context.extras["ai_provider"] = manager.last_provider or context.extras.get(
            "ai_provider", ""
        )
        context.extras["ai_model"] = manager.last_model or context.extras.get(
            "ai_model", ""
        )
        context.extras["rewrite_time"] = float(manager.last_duration or 0.0)
        context.extras["ai_time_total"] = float(
            context.extras.get("ai_time_total", 0.0)
        ) + float(manager.last_duration or 0.0)

        data = {
            "provider": manager.last_provider or "",
            "model": manager.last_model or "",
            "duration": float(manager.last_duration or 0.0),
            "text_length": len(updated.text or ""),
            "memory_brief_chars": len(memory_payload["brief"]),
            "similar_publications": len(context.similar_publications),
            "related_facts": len(context.related_facts),
        }
        self.logger.info(
            "RewriteAgent: done url=%s provider=%s memory_facts=%s similar=%s",
            publication.url,
            data["provider"] or "none",
            data["related_facts"],
            data["similar_publications"],
        )
        self.agents_logger.info(
            "RewriteAgent: memory_payload_keys=%s",
            list(memory_payload.keys()),
        )
        # Avoid huge log lines; keep a compact JSON sample in debug only.
        self.logger.debug(
            "RewriteAgent: memory brief=%s",
            json.dumps(
                {
                    "facts": data["related_facts"],
                    "similar": data["similar_publications"],
                    "brief_len": data["memory_brief_chars"],
                },
                ensure_ascii=False,
            ),
        )
        return self._ok(message="rewrite complete", data=data)
