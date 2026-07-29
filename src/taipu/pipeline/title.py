"""Title stage — AI headline generation."""

from __future__ import annotations

from dataclasses import replace

from taipu.pipeline.base import PipelineContext, PipelineStage


class TitleStage(PipelineStage):
    """Generate a short title (max 70 characters) via the ``title`` prompt."""

    name = "title"
    MAX_LEN = 70

    def is_enabled(self, context: PipelineContext) -> bool:
        return bool(context.enable_title)

    def process(self, context: PipelineContext) -> PipelineContext:
        publication = context.publication
        if publication is None:
            raise RuntimeError("TitleStage: publication is missing")

        original_text = publication.text
        self.logger.info("TitleStage: generating title for %s", publication.url)
        result = context.provider_manager.rewrite(publication, prompt="title")
        context.extras["ai_time_total"] = float(context.extras.get("ai_time_total", 0.0)) + (
            float(context.provider_manager.last_duration or 0.0)
        )
        if context.provider_manager.last_provider:
            context.extras["ai_provider"] = context.provider_manager.last_provider
            context.extras["ai_model"] = context.provider_manager.last_model
        generated = normalize_title(result.text or "", self.MAX_LEN)
        if not generated:
            self.logger.warning(
                "TitleStage: empty AI title, keeping original for %s",
                publication.url,
            )
            context.publication = replace(result, text=original_text)
            return context

        context.publication = replace(
            result,
            title=generated,
            text=original_text,
        )
        self.logger.info("TitleStage: title set to %r", generated)
        return context


def normalize_title(value: str, max_len: int) -> str:
    """Trim whitespace/quotes and enforce max length."""
    text = (value or "").strip().strip('"').strip("'").strip()
    if len(text) <= max_len:
        return text
    clipped = text[:max_len].rstrip()
    if " " in clipped:
        clipped = clipped.rsplit(" ", 1)[0]
    return clipped.rstrip(".,;:-")
