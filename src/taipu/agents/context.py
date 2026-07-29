"""Shared mutable context for the multi-agent chain."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from taipu.clients.telegram_client import TelegramPublisher
from taipu.database import Database
from taipu.processor import Publication
from taipu.providers.provider_manager import ProviderManager
from taipu.quality.duplicate_detector import DuplicateDetector
from taipu.quality.quality_checker import QualityChecker, QualityReport
from taipu.rss import RSSEntry

if TYPE_CHECKING:
    from taipu.agents.results import AgentResult
    from taipu.analytics import AnalyticsService
    from taipu.analytics.publication_history import PublicationHistory
    from taipu.analytics.topic_detector import TopicDetector
    from taipu.memory.memory_manager import MemoryManager
    from taipu.parsers.research_manager import ResearchManager
    from taipu.publishers.publisher_manager import PublisherManager


@dataclass
class AgentContext:
    """
    Shared state passed through the agent chain.

    Mirrors key fields of ``PipelineContext`` so agents can reuse
    existing pipeline stages (e.g. ``PublishStage``) without changing
    the Pipeline architecture.
    """

    database: Database
    publisher: TelegramPublisher
    provider_manager: ProviderManager
    quality_checker: QualityChecker
    duplicate_detector: DuplicateDetector
    analytics: AnalyticsService | None = None
    publication_history: PublicationHistory | None = None
    topic_detector: TopicDetector | None = None
    research_manager: ResearchManager | None = None
    memory_manager: MemoryManager | None = None
    publisher_manager: PublisherManager | None = None
    content_manager: Any | None = None

    rss_feeds: list[str] = field(default_factory=list)
    max_items_per_run: int = 10
    enable_rewrite: bool = True
    enable_title: bool = True
    enable_summary: bool = True
    enable_publish: bool = True
    minimum_quality_score: int = 70
    duplicate_threshold: float = 0.9
    forbidden_words: list[str] = field(default_factory=list)

    entries: list[RSSEntry] = field(default_factory=list)
    entry: RSSEntry | None = None
    publication: Publication | None = None
    quality_report: QualityReport | None = None

    research: dict[str, Any] = field(default_factory=dict)
    research_report: dict[str, Any] = field(default_factory=dict)
    seo: dict[str, Any] = field(default_factory=dict)
    memory_context: dict[str, Any] = field(default_factory=dict)
    memory_report: dict[str, Any] = field(default_factory=dict)
    similar_publications: list[dict[str, Any]] = field(default_factory=list)
    related_facts: list[dict[str, Any]] = field(default_factory=list)
    knowledge_graph_context: list[dict[str, Any]] = field(default_factory=list)

    abort_remaining: bool = False
    abort_reason: str = ""
    batch_urls: set[str] = field(default_factory=set)
    extras: dict[str, Any] = field(default_factory=dict)
    last_result: AgentResult | None = None
    chain_results: list[AgentResult] = field(default_factory=list)

    stats: dict[str, int] = field(
        default_factory=lambda: {
            "total": 0,
            "new": 0,
            "published": 0,
            "skipped": 0,
            "errors": 0,
            "rejected": 0,
        }
    )

    def reset_item(self) -> None:
        """Clear per-item state before processing the next RSS entry."""
        self.publication = None
        self.quality_report = None
        self.research = {}
        self.research_report = {}
        self.seo = {}
        self.memory_context = {}
        self.memory_report = {}
        self.similar_publications = []
        self.related_facts = []
        self.knowledge_graph_context = []
        self.abort_remaining = False
        self.abort_reason = ""
        self.last_result = None
        self.chain_results = []
        self.extras["ai_provider"] = ""
        self.extras["ai_model"] = ""
        self.extras["rewrite_time"] = 0.0
        self.extras["ai_time_total"] = 0.0
        self.extras.pop("memory_report", None)
        self.extras.pop("memory_context", None)
        self.extras.pop("memory_brief", None)

    def abort(self, reason: str) -> None:
        """Soft-stop remaining agents for the current item when possible."""
        self.abort_remaining = True
        self.abort_reason = reason
