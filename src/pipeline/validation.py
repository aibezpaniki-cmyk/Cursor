"""Validation stage — reject invalid or duplicate publications."""

from __future__ import annotations

import re

from pipeline.base import PipelineContext, PipelineStage


_FORBIDDEN_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


class ValidationStage(PipelineStage):
    """
    Validate the current publication.

    Checks:
    - empty text
    - too short / too long
    - duplicates (database + current batch)
    - forbidden control characters
    """

    name = "validation"

    def process(self, context: PipelineContext) -> PipelineContext:
        publication = context.publication
        if publication is None:
            raise RuntimeError("ValidationStage: publication is missing")

        text = (publication.text or "").strip()
        url = (publication.url or "").strip()

        if not text:
            context.reject("validation: empty text")
        elif len(text) < context.min_text_length:
            context.reject(
                f"validation: text too short ({len(text)} < {context.min_text_length})"
            )
        elif len(text) > context.max_text_length:
            context.reject(
                f"validation: text too long ({len(text)} > {context.max_text_length})"
            )
        elif _FORBIDDEN_RE.search(text):
            context.reject("validation: forbidden control characters in text")
        elif not url:
            context.reject("validation: empty url")
        elif url in context.batch_urls:
            context.reject("validation: duplicate url in current batch")
        elif context.database.is_published(url):
            context.reject("validation: already published")

        if context.rejected:
            self.logger.warning(
                "ValidationStage: rejected %s (%s)",
                url,
                context.reject_reason,
            )
            if "already published" in context.reject_reason or "duplicate" in (
                context.reject_reason
            ):
                context.stats["skipped"] += 1
            else:
                context.stats["rejected"] += 1
            return context

        context.batch_urls.add(url)
        context.stats["new"] += 1
        self.logger.info("ValidationStage: accepted %s", url)
        return context
