"""Shared dataclasses for the memory system."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class ResearchReport:
    """Normalized research payload accepted by ``MemoryManager``."""

    url: str
    title: str
    content: str
    topic: str = ""
    language: str = ""
    category: str = ""
    keywords: list[str] = field(default_factory=list)
    author: str = ""
    published_at: str = ""
    images: list[str] = field(default_factory=list)
    provider: str = ""
    quality_score: float = 0.0
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_context(
        cls,
        *,
        url: str,
        title: str,
        content: str,
        research: dict[str, Any] | None = None,
        provider: str = "",
        quality_score: float = 0.0,
        metadata: dict[str, Any] | None = None,
    ) -> ResearchReport:
        data = research if isinstance(research, dict) else {}
        article = data.get("article") if isinstance(data.get("article"), dict) else {}
        keywords = data.get("keywords") or []
        if not isinstance(keywords, list):
            keywords = []
        return cls(
            url=url or "",
            title=title or "",
            content=content or "",
            topic=str(data.get("topic", "") or ""),
            language=str(data.get("language", "") or ""),
            category=str(data.get("category", "") or ""),
            keywords=[str(item) for item in keywords if str(item).strip()],
            author=str(article.get("author", "") or ""),
            published_at=str(article.get("published_at", "") or ""),
            images=[
                str(item)
                for item in (article.get("images") or [])
                if str(item).strip()
            ],
            provider=provider or "",
            quality_score=float(quality_score or 0.0),
            metadata=dict(metadata or {}),
        )


@dataclass
class MemoryReport:
    """Summary of one memory update cycle."""

    entities_updated: int = 0
    new_entities: int = 0
    relations_created: int = 0
    facts_added: int = 0
    duplicates_found: int = 0
    similar_publications: int = 0
    topics_updated: int = 0
    keywords_updated: int = 0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class MemoryContext:
    """Context passed to RewriteAgent and downstream agents."""

    research_report: dict[str, Any] = field(default_factory=dict)
    similar_publications: list[dict[str, Any]] = field(default_factory=list)
    related_facts: list[dict[str, Any]] = field(default_factory=list)
    knowledge_graph_context: list[dict[str, Any]] = field(default_factory=list)
    memory_report: dict[str, Any] = field(default_factory=dict)
    entities: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def brief(self, max_facts: int = 5, max_similar: int = 3) -> str:
        """Compact text brief for prompts / metadata."""
        lines: list[str] = []
        if self.entities:
            names = ", ".join(
                str(item.get("canonical_name", ""))
                for item in self.entities[:8]
                if item.get("canonical_name")
            )
            if names:
                lines.append(f"Entities: {names}")
        for fact in self.related_facts[:max_facts]:
            text = str(fact.get("fact", "") or "").strip()
            if text:
                lines.append(f"Fact: {text}")
        for rel in self.knowledge_graph_context[:max_facts]:
            lines.append(
                "{0} —{1}→ {2}".format(
                    rel.get("source", ""),
                    rel.get("relation", ""),
                    rel.get("target", ""),
                )
            )
        for item in self.similar_publications[:max_similar]:
            title = str(item.get("title", "") or "").strip()
            score = item.get("score")
            if title:
                lines.append(f"Similar ({score}): {title}")
        return "\n".join(lines)
