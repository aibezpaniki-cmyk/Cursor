"""SEOAgent — keywords, description, and slug."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import replace

from taipu.agents.base import BaseAgent
from taipu.agents.context import AgentContext
from taipu.agents.results import AgentResult
from taipu.pipeline.summary import normalize_summary

_SLUG_RE = re.compile(r"[^a-z0-9а-яё]+", re.IGNORECASE)
_DASH_RE = re.compile(r"-{2,}")


class SEOAgent(BaseAgent):
    """Build SEO fields: keywords, description, slug."""

    name = "SEOAgent"
    MAX_DESCRIPTION = 160
    MAX_SLUG = 80

    def run(self, context: AgentContext) -> AgentResult:
        publication = context.publication
        assert publication is not None

        keywords = list(context.research.get("keywords") or [])
        if not keywords and isinstance(publication.metadata, dict):
            raw = publication.metadata.get("keywords") or []
            if isinstance(raw, list):
                keywords = [str(item) for item in raw if str(item).strip()]

        description = ""
        original_text = publication.text
        try:
            seo_result = context.provider_manager.rewrite(publication, prompt="seo")
            context.extras["ai_time_total"] = float(
                context.extras.get("ai_time_total", 0.0)
            ) + float(context.provider_manager.last_duration or 0.0)
            description = normalize_summary(seo_result.text or "", self.MAX_DESCRIPTION)
            publication = replace(seo_result, text=original_text)
        except Exception as exc:  # noqa: BLE001 — SEO description is optional
            self.logger.warning("SEOAgent: AI description failed: %s", exc)

        if not description:
            summary = ""
            if isinstance(publication.metadata, dict):
                summary = str(publication.metadata.get("summary", "") or "")
            description = normalize_summary(
                summary or publication.text or publication.title,
                self.MAX_DESCRIPTION,
            )

        if not keywords:
            keywords = [
                word
                for word in re.findall(
                    r"[a-zA-Zа-яА-ЯёЁ]{4,}",
                    f"{publication.title} {description}".lower(),
                )
            ][:8]

        slug = slugify(publication.title or "post", max_len=self.MAX_SLUG)

        seo = {
            "keywords": keywords,
            "description": description,
            "slug": slug,
        }
        context.seo = seo

        metadata = dict(publication.metadata or {})
        metadata["seo"] = seo
        metadata["keywords"] = keywords
        metadata["description"] = description
        metadata["slug"] = slug
        context.publication = replace(publication, metadata=metadata)

        self.logger.info(
            "SEOAgent: slug=%s keywords=%s url=%s",
            slug,
            keywords,
            publication.url,
        )
        return self._ok(message="seo complete", data=seo)


def slugify(value: str, max_len: int = 80) -> str:
    """Build a URL-friendly slug from a title."""
    text = unicodedata.normalize("NFKC", value or "").strip().lower()
    text = _SLUG_RE.sub("-", text)
    text = _DASH_RE.sub("-", text).strip("-")
    if not text:
        return "post"
    if len(text) <= max_len:
        return text
    clipped = text[:max_len].rstrip("-")
    if "-" in clipped:
        clipped = clipped.rsplit("-", 1)[0]
    return clipped or "post"
