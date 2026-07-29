"""SEO title / description / keywords / slug optimizer."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import asdict, dataclass, field
from typing import Any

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
    }
)


@dataclass(slots=True)
class SEOBundle:
    """SEO fields for a content version / article."""

    title: str
    description: str
    keywords: list[str] = field(default_factory=list)
    slug: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class SEOOptimizer:
    """Build SEO title, description, keywords, and slug."""

    def __init__(self) -> None:
        self.logger = get_logger()

    def optimize(
        self,
        *,
        title: str,
        text: str = "",
        summary: str = "",
        tags: Iterable[str] | None = None,
        url: str = "",
    ) -> SEOBundle:
        base_title = (title or "").strip() or "Untitled"
        seo_title = base_title if len(base_title) <= 60 else base_title[:57].rstrip() + "…"

        source = (summary or "").strip() or (text or "").strip()
        description = re.sub(r"\s+", " ", source)
        if len(description) > 160:
            description = description[:157].rsplit(" ", 1)[0].rstrip(".,;") + "…"
        if not description:
            description = seo_title

        keywords = self._keywords(base_title, text, tags=tags)
        slug = self._slug(base_title, url=url)

        bundle = SEOBundle(
            title=seo_title,
            description=description,
            keywords=keywords,
            slug=slug,
        )
        self.logger.info(
            "SEOOptimizer: title_len=%s desc_len=%s keywords=%s slug=%s",
            len(bundle.title),
            len(bundle.description),
            len(bundle.keywords),
            bundle.slug,
        )
        return bundle

    def _keywords(
        self,
        title: str,
        text: str,
        *,
        tags: Iterable[str] | None = None,
        limit: int = 10,
    ) -> list[str]:
        candidates: list[str] = []
        for tag in tags or []:
            candidates.append(str(tag).strip().lower())
        for word in _WORD_RE.findall(f"{title} {text}".lower()):
            if word not in _STOP:
                candidates.append(word)
        seen: set[str] = set()
        result: list[str] = []
        for item in candidates:
            if not item or item in seen:
                continue
            seen.add(item)
            result.append(item)
            if len(result) >= limit:
                break
        return result

    @staticmethod
    def _slug(title: str, *, url: str = "") -> str:
        if url:
            path = url.rstrip("/").split("/")[-1]
            path = re.sub(r"[^a-zA-Z0-9\-]+", "-", path).strip("-").lower()
            if path:
                return path[:80]
        raw = title.lower().strip()
        raw = re.sub(r"[^a-z0-9а-яё\s\-]+", "", raw, flags=re.IGNORECASE)
        raw = re.sub(r"[\s_]+", "-", raw).strip("-")
        # Prefer ascii-ish slug; keep unicode letters if present.
        return (raw or "post")[:80]
