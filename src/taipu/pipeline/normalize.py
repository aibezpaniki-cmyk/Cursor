"""Normalize stage — clean HTML and whitespace, build Publication."""

from __future__ import annotations

import html
import re

from taipu.pipeline.base import PipelineContext, PipelineStage
from taipu.processor import Publication
from taipu.utils.urls import normalize_url

_TAG_RE = re.compile(r"<[^>]+>", re.DOTALL)
_SPACE_RE = re.compile(r"\s+")


def strip_html(value: str) -> str:
    """Remove HTML tags and unescape entities."""
    text = _TAG_RE.sub(" ", value or "")
    text = html.unescape(text)
    return text


def normalize_whitespace(value: str) -> str:
    """Collapse repeated whitespace and trim."""
    return _SPACE_RE.sub(" ", value or "").strip()


class NormalizeStage(PipelineStage):
    """Convert the current RSS entry into a cleaned ``Publication``."""

    name = "normalize"

    def process(self, context: PipelineContext) -> PipelineContext:
        entry = context.entry
        if entry is None:
            raise RuntimeError("NormalizeStage: context.entry is missing")

        title = normalize_whitespace(strip_html(entry.title or ""))
        text = normalize_whitespace(strip_html(entry.summary or ""))
        original_url = (entry.url or "").strip()
        dedup_key = normalize_url(original_url) or original_url
        source = (entry.source or "").strip()
        published = (entry.published or "").strip()

        if not original_url:
            context.reject("normalize: empty url")
            self.logger.error("NormalizeStage: empty url for title=%r", title)
            return context

        context.publication = Publication(
            title=title or "(no title)",
            text=text,
            url=original_url,
            source=source,
            published=published,
            tags=[],
            image=None,
            metadata={},
            dedup_key=dedup_key,
        )
        self.logger.info("NormalizeStage: normalized %s (dedup=%s)", original_url, dedup_key)
        return context
