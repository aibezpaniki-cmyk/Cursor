"""Base publisher types for multi-platform publishing."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Any

from taipu.logger import get_logger

STATUSES = (
    "pending",
    "processing",
    "published",
    "partially_published",
    "failed",
    "failed_permanent",
    "retry",
    "unknown",
    "needs_manual_review",
    "waiting_part",
    "cancelled",
)


@dataclass
class PublicationResult:
    """Outcome of a single platform publish attempt."""

    status: str
    platform: str
    url: str = ""
    published_at: str = ""
    duration: float = 0.0
    error: str | None = None
    queue_id: int | None = None
    retryable: bool = True
    retry_after: float | None = None
    message_id: int | None = None
    chat_id: str | None = None
    uncertain: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @staticmethod
    def now_iso() -> str:
        return datetime.now(UTC).isoformat()


@dataclass
class PublishPayload:
    """Normalized content ready for any publisher."""

    title: str
    text: str
    url: str
    source: str = ""
    summary: str = ""
    image: str | None = None
    tags: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_publication(cls, publication: Any) -> PublishPayload:
        metadata = {}
        if isinstance(getattr(publication, "metadata", None), dict):
            metadata = dict(publication.metadata)
        summary = str(metadata.get("summary", "") or "")
        tags = list(getattr(publication, "tags", None) or [])
        return cls(
            title=str(getattr(publication, "title", "") or ""),
            text=str(getattr(publication, "text", "") or ""),
            url=str(getattr(publication, "url", "") or ""),
            source=str(getattr(publication, "source", "") or ""),
            summary=summary,
            image=getattr(publication, "image", None),
            tags=[str(tag) for tag in tags if str(tag).strip()],
            metadata=metadata,
        )


class BasePublisher(ABC):
    """Abstract multi-platform publisher adapter."""

    name: str = "base"

    def __init__(
        self,
        enabled: bool = True,
        timeout: int = 30,
        **settings: Any,
    ) -> None:
        self.enabled = bool(enabled)
        self.timeout = int(timeout) if timeout else 30
        self.settings = dict(settings)
        self.logger = get_logger()

    def is_ready(self) -> bool:
        """Return True when this publisher can accept jobs."""
        return self.enabled

    @abstractmethod
    def publish(self, payload: PublishPayload) -> PublicationResult:
        """Publish payload to the target platform."""
        raise NotImplementedError
