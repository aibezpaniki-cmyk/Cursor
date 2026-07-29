"""Publish stage — multi-platform publish with Telegram-compatible persistence."""

from __future__ import annotations

from taipu.clients.telegram_client import SendResult
from taipu.errors import PublishError, RateLimitError
from taipu.pipeline.base import PipelineContext, PipelineStage
from taipu.processor import Publication
from taipu.utils.urls import normalize_url


class PublishStage(PipelineStage):
    """Publish the current publication via PublisherManager or Telegram fallback."""

    name = "publish"

    def is_enabled(self, context: PipelineContext) -> bool:
        return bool(context.enable_publish)

    def process(self, context: PipelineContext) -> PipelineContext:
        publication = context.publication
        if publication is None:
            raise RuntimeError("PublishStage: publication is missing")

        report = context.quality_report
        if report is None:
            context.reject("publish: missing quality report")
            context.stats["rejected"] += 1
            self.logger.error("PublishStage: quality report is missing")
            return context

        if report.duplicates or not report.valid:
            context.reject(
                "publish: blocked by quality report "
                f"(valid={report.valid}, duplicates={report.duplicates})"
            )
            context.stats["skipped" if report.duplicates else "rejected"] += 1
            self.logger.warning(
                "PublishStage: skip publish for %s valid=%s duplicates=%s",
                publication.url,
                report.valid,
                report.duplicates,
            )
            return context

        url_key = (
            publication.dedup_key
            or normalize_url(publication.url)
            or (publication.url or "").strip()
        )
        self.logger.info("PublishStage: sending %s", publication.url)

        if context.content_manager is not None:
            try:
                studio = context.content_manager.adapt_to_metadata(publication)
                context.extras["content_studio"] = {
                    "versions": len(studio.get("versions") or {}),
                    "ctr_heuristic_score": studio.get("ctr_heuristic_score"),
                    "headline_score": studio.get("headline_score"),
                    "cta_score": studio.get("cta_score"),
                }
            except Exception as exc:  # noqa: BLE001
                self.logger.warning("PublishStage: content studio skipped (%s)", exc)

        claimed = context.database.begin_publication(
            source=publication.source,
            title=publication.title,
            url=url_key,
            notes="in_flight",
        )
        if not claimed:
            context.reject("publish: could not claim url (already in_flight/published)")
            context.stats["skipped"] += 1
            self.logger.warning("PublishStage: claim failed for %s", url_key)
            return context

        success = False
        notes = publication.metadata.get("summary", publication.published)
        message_id: int | None = None
        chat_id: str | None = None
        try:
            if context.publisher_manager is not None:
                results = context.publisher_manager.publish(publication)
                context.extras["platform_results"] = [item.to_dict() for item in results]
                context.extras["platform_stats"] = context.publisher_manager.platform_stats()
                success = context.publisher_manager.any_published(results)
                if not success:
                    notes = "multi-platform publish failed"
                else:
                    published_platforms = [
                        item.platform for item in results if item.status == "published"
                    ]
                    notes = f"platforms={','.join(published_platforms)}"
                    for item in results:
                        if item.platform == "telegram" and item.message_id is not None:
                            message_id = item.message_id
                            chat_id = item.chat_id
                            break
            else:
                message = format_telegram_message(publication)
                send_result = context.publisher.send_message(message)
                success = bool(send_result)
                if isinstance(send_result, SendResult):
                    message_id = send_result.message_id
                    chat_id = send_result.chat_id
                    notes = f"telegram message_id={message_id}"
                if not success:
                    notes = "telegram send_message failed"
        except PublishError as exc:
            retry_note = str(exc)
            if isinstance(exc, RateLimitError) and exc.retry_after is not None:
                retry_note = f"{exc}; retry_after={exc.retry_after}"
            final_status = "failed" if exc.retryable else "failed_permanent"
            try:
                context.database.finalize_publication(
                    url=url_key,
                    status=final_status,
                    notes=f"publish error: {retry_note}"[:500],
                )
            except Exception as finalize_exc:  # noqa: BLE001
                self.logger.exception(
                    "PublishStage: failed to mark %s after PublishError (%s)",
                    final_status,
                    finalize_exc,
                )
            context.stats["errors"] += 1
            self.logger.error(
                "PublishStage: publish error for %s status=%s retryable=%s (%s)",
                url_key,
                final_status,
                exc.retryable,
                exc,
            )
            return context
        except Exception:
            try:
                context.database.finalize_publication(
                    url=url_key,
                    status="failed",
                    notes="publish raised",
                )
            except Exception as finalize_exc:  # noqa: BLE001
                self.logger.exception(
                    "PublishStage: failed to mark failed after raise (%s)",
                    finalize_exc,
                )
            raise

        if success:
            try:
                saved = context.database.finalize_publication(
                    url=url_key,
                    status="published",
                    notes=str(notes or ""),
                    message_id=message_id,
                    chat_id=chat_id,
                )
            except Exception as finalize_exc:  # noqa: BLE001
                self.logger.exception(
                    "PublishStage: finalize after send failed for %s (%s); "
                    "attempting recovery mark",
                    url_key,
                    finalize_exc,
                )
                try:
                    saved = context.database.finalize_publication(
                        url=url_key,
                        status="published",
                        notes=f"sent_finalize_recovery: {finalize_exc}"[:500],
                        message_id=message_id,
                        chat_id=chat_id,
                    )
                except Exception as recovery_exc:  # noqa: BLE001
                    self.logger.exception(
                        "PublishStage: recovery finalize failed for %s (%s)",
                        url_key,
                        recovery_exc,
                    )
                    saved = False

            stored = context.duplicate_detector.save_article(
                title=publication.title,
                content=publication.text or "",
                source=publication.source,
            )
            remembered = self._remember(context)
            if saved and stored:
                context.stats["published"] += 1
                self.logger.info(
                    "PublishStage: published %s (history=%s message_id=%s)",
                    url_key,
                    remembered,
                    message_id,
                )
            else:
                context.stats["errors"] += 1
                self.logger.error(
                    "PublishStage: sent but failed to persist %s "
                    "(publications=%s published_articles=%s history=%s)",
                    url_key,
                    saved,
                    stored,
                    remembered,
                )
            return context

        try:
            context.database.finalize_publication(
                url=url_key,
                status="failed",
                notes=str(notes or "publish failed"),
            )
        except Exception as finalize_exc:  # noqa: BLE001
            self.logger.exception(
                "PublishStage: failed to mark failed for %s (%s)",
                url_key,
                finalize_exc,
            )
        context.stats["errors"] += 1
        self.logger.error("PublishStage: publish failed for %s", url_key)
        return context

    def _remember(self, context: PipelineContext) -> bool:
        history = context.publication_history
        publication = context.publication
        report = context.quality_report
        if history is None or publication is None or report is None:
            return False

        summary = ""
        if isinstance(publication.metadata, dict):
            summary = str(publication.metadata.get("summary", "") or "")

        topic = "Другое"
        if context.topic_detector is not None:
            topic = context.topic_detector.detect(
                title=publication.title,
                content=publication.text or "",
                summary=summary,
            )

        uniqueness = float(getattr(report, "uniqueness", 100.0) or 100.0)
        duplicate_score = round(max(0.0, (100.0 - uniqueness) / 100.0), 4)
        rewrite_time = float(
            context.extras.get("rewrite_time") or context.extras.get("ai_time_total") or 0.0
        )

        return history.add(
            source=publication.source,
            title=publication.title,
            summary=summary,
            content=publication.text or "",
            provider=str(context.extras.get("ai_provider", "") or ""),
            model=str(context.extras.get("ai_model", "") or ""),
            quality_score=float(report.score),
            duplicate_score=duplicate_score,
            rewrite_time=rewrite_time,
            topic=topic,
        )


def format_telegram_message(publication: Publication) -> str:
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
