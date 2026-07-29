"""Shared types and base class for article parsers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from typing import Any

from taipu.logger import get_logger


@dataclass
class ParsedArticle:
    """Unified article payload returned by every parser."""

    title: str
    content: str
    author: str
    published_at: str
    language: str
    url: str
    images: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable representation."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ParsedArticle:
        """Rebuild a ``ParsedArticle`` from a cached dict."""
        images = data.get("images") or []
        if not isinstance(images, list):
            images = []
        metadata = data.get("metadata") or {}
        if not isinstance(metadata, dict):
            metadata = {}
        return cls(
            title=str(data.get("title", "") or ""),
            content=str(data.get("content", "") or ""),
            author=str(data.get("author", "") or ""),
            published_at=str(data.get("published_at", "") or ""),
            language=str(data.get("language", "") or ""),
            url=str(data.get("url", "") or ""),
            images=[str(item) for item in images if str(item).strip()],
            metadata=dict(metadata),
        )

    @property
    def size(self) -> int:
        """Approximate article size in characters (title + content)."""
        return len(self.title or "") + len(self.content or "")


class ParserError(Exception):
    """Raised when a parser cannot extract an article from a URL."""


class BaseParser(ABC):
    """Abstract parser adapter."""

    name: str = "base"

    def __init__(
        self,
        enabled: bool = True,
        timeout: int = 30,
        api_key: str = "",
        base_url: str = "",
        **kwargs: Any,
    ) -> None:
        self.enabled = bool(enabled)
        self.timeout = int(timeout) if timeout else 30
        self.api_key = str(api_key or "").strip()
        self.base_url = str(base_url or "").strip()
        self.settings = dict(kwargs)
        self.logger = get_logger()

    def is_ready(self) -> bool:
        """Return True if this parser can be attempted."""
        return self.enabled

    @abstractmethod
    def parse(self, url: str) -> ParsedArticle:
        """Fetch and normalize an article from ``url``."""
        raise NotImplementedError
