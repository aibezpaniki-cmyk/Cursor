"""Summary stage — AI short description generation."""

from __future__ import annotations

from dataclasses import replace

from taipu.pipeline.base import PipelineContext, PipelineStage


class SummaryStage(PipelineStage):
    """Generate a short summary (max 200 characters) via the ``summary`` prompt."""

    name = "summary"
    MAX_LEN = 200

    def is_enabled(self, context: PipelineContext) -> bool:
        return bool(context.enable_summary)

    def process(self, context: PipelineContext) -> PipelineContext:
        publication = context.publication
        if publication is None:
            raise RuntimeError("SummaryStage: publication is missing")

        original_text = publication.text
        self.logger.info("SummaryStage: generating summary for %s", publication.url)
        result = context.provider_manager.rewrite(publication, prompt="summary")
        context.extras["ai_time_total"] = float(context.extras.get("ai_time_total", 0.0)) + (
            float(context.provider_manager.last_duration or 0.0)
        )
        if context.provider_manager.last_provider:
            context.extras["ai_provider"] = context.provider_manager.last_provider
            context.extras["ai_model"] = context.provider_manager.last_model
        summary = normalize_summary(result.text or "", self.MAX_LEN)
        metadata = dict(result.metadata or {})
        if summary:
            metadata["summary"] = summary
            self.logger.info("SummaryStage: summary set (%s chars)", len(summary))
        else:
            self.logger.warning(
                "SummaryStage: empty AI summary for %s",
                publication.url,
            )

        context.publication = replace(
            result,
            text=original_text,
            metadata=metadata,
        )
        return context


def normalize_summary(value: str, max_len: int) -> str:
    """Trim and enforce max summary length."""
    text = (value or "").strip()
    if len(text) <= max_len:
        return text
    clipped = text[:max_len].rstrip()
    if " " in clipped:
        clipped = clipped.rsplit(" ", 1)[0]
    return clipped.rstrip(".,;:-")
