"""Hashtag generation for Content Studio."""

from __future__ import annotations

import re
from collections.abc import Iterable

from taipu.logger import get_logger

_WORD_RE = re.compile(r"[a-zA-Zа-яА-ЯёЁ0-9]{3,}")
_STOP = frozenset(
    {
        "the",
        "and",
        "for",
        "with",
        "this",
        "that",
        "from",
        "are",
        "was",
        "were",
        "это",
        "как",
        "для",
        "что",
        "или",
        "при",
        "также",
        "после",
        "which",
        "have",
        "been",
    }
)


class HashtagGenerator:
    """Create ranked hashtags from title, body, tags, and topic."""

    def __init__(self) -> None:
        self.logger = get_logger()

    def generate(
        self,
        *,
        title: str = "",
        text: str = "",
        tags: Iterable[str] | None = None,
        topic: str = "",
        keywords: Iterable[str] | None = None,
        limit: int = 8,
        prefix: str = "#",
    ) -> list[str]:
        candidates: list[str] = []
        if topic:
            candidates.append(topic)
        for tag in tags or []:
            candidates.append(str(tag))
        for key in keywords or []:
            candidates.append(str(key))

        blob = f"{title} {text}"
        for word in _WORD_RE.findall(blob.lower()):
            if word not in _STOP:
                candidates.append(word)

        seen: set[str] = set()
        hashtags: list[str] = []
        for item in candidates:
            cleaned = re.sub(r"[^\wа-яА-ЯёЁ]+", "", str(item), flags=re.UNICODE)
            if len(cleaned) < 3:
                continue
            key = cleaned.casefold()
            if key in seen:
                continue
            seen.add(key)
            hashtags.append(f"{prefix}{cleaned}")
            if len(hashtags) >= max(1, limit):
                break

        self.logger.info("HashtagGenerator: count=%s", len(hashtags))
        return hashtags
