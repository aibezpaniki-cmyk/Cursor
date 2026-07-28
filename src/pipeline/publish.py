"""Publish stage — send to Telegram and persist status."""

from __future__ import annotations

from pipeline.base import PipelineContext, PipelineStage


class PublishStage(PipelineStage):
    """Publish the current publication to Telegram and store the result."""

    name = "publish"

    def is_enabled(self, context: PipelineContext) -> bool:
        return bool(context.enable_publish)

    def process(self, context: PipelineContext) -> PipelineContext:
        publication = context.publication
        if publication is None:
            raise RuntimeError("PublishStage: publication is missing")

        message = format_telegram_message(publication)
        self.logger.info("PublishStage: sending %s", publication.url)

        if context.publisher.send_message(message):
            saved = context.database.add_publication(
                source=publication.source,
                title=publication.title,
                url=publication.url,
                status="success",
                notes=publication.metadata.get("summary", publication.published),
            )
            if saved:
                context.stats["published"] += 1
                self.logger.info("PublishStage: published %s", publication.url)
            else:
                context.stats["errors"] += 1
                self.logger.error(
                    "PublishStage: sent but failed to save %s",
                    publication.url,
                )
            return context

        context.database.add_publication(
            source=publication.source,
            title=publication.title,
            url=publication.url,
            status="failed",
            notes="telegram send_message failed",
        )
        context.stats["errors"] += 1
        self.logger.error("PublishStage: telegram send failed for %s", publication.url)
        return context


def format_telegram_message(publication) -> str:
    """Build the Telegram message body from a publication."""
    title = publication.title or ""
    text = (publication.text or "").strip()
    summary = ""
    if isinstance(publication.metadata, dict):
        summary = str(publication.metadata.get("summary", "") or "").strip()

    parts = [f"📰 {title}", ""]
    body = text or summary
    if body:
        parts.append(body)
        parts.append("")
    parts.append(publication.url or "")
    return "\n".join(parts).rstrip() + "\n"
