"""PublisherManager — multi-platform publish orchestration with queue + retry."""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path
from typing import Any

from taipu.clients.telegram_client import TelegramPublisher, split_telegram_text
from taipu.errors import PublishError, SendUncertainError
from taipu.logger import get_logger
from taipu.paths import resolve_project_root
from taipu.publishers.base_publisher import (
    BasePublisher,
    PublicationResult,
    PublishPayload,
)
from taipu.publishers.dzen_publisher import DzenPublisher
from taipu.publishers.queue import PublicationQueue, QueueItem
from taipu.publishers.retry_manager import RetryManager
from taipu.publishers.social.social_media_manager import SOCIAL_PLATFORMS, SocialMediaManager
from taipu.publishers.telegram_publisher import TelegramPlatformPublisher, format_telegram_payload
from taipu.publishers.vk_publisher import VKPublisher
from taipu.publishers.webhook_publisher import WebhookPublisher
from taipu.publishers.wordpress_publisher import WordPressPublisher

_RESULT_STATUSES = frozenset(
    {
        "published",
        "partially_published",
        "failed",
        "failed_permanent",
        "retry",
        "pending",
        "unknown",
        "needs_manual_review",
        "waiting_part",
    }
)


class PublisherManager:
    """
    Receive ready content and publish to all enabled platforms.

    Uses ``queue.db`` states: pending → processing →
    published|partially_published|retry|failed|failed_permanent|unknown|
    needs_manual_review. Telegram long text is split into one queue item per
    part before enqueue; later parts stay ``waiting_part`` until the previous
    part publishes.
    """

    def __init__(
        self,
        *,
        publishers_config: dict[str, Any] | None = None,
        bot_token: str = "",
        channel_id: str = "",
        telegram_client: TelegramPublisher | None = None,
        queue_db_path: str | Path | None = None,
        max_attempts: int = 3,
        base_delay_seconds: float = 30.0,
        publishers: Iterable[BasePublisher] | None = None,
    ) -> None:
        self.logger = get_logger()
        self.queue = PublicationQueue(
            queue_db_path or (resolve_project_root() / "data" / "queue.db")
        )
        self.retry_manager = RetryManager(
            self.queue,
            max_attempts=max_attempts,
            base_delay_seconds=base_delay_seconds,
        )
        self.max_attempts = max(1, int(max_attempts))
        self.last_results: list[PublicationResult] = []
        self.publishers_config = dict(publishers_config or {})
        self.social_manager = SocialMediaManager(config=self.publishers_config)
        self._telegram_client = telegram_client

        if publishers is not None:
            self.publishers: list[BasePublisher] = list(publishers)
        else:
            classic = self._build_publishers(
                self.publishers_config,
                bot_token=bot_token,
                channel_id=channel_id,
                telegram_client=telegram_client,
            )
            classic_names = {item.name for item in classic}
            social = [
                item for item in self.social_manager.publishers if item.name not in classic_names
            ]
            self.publishers = classic + social

        for publisher in self.publishers:
            self.logger.info(
                "PublisherManager: registered %s enabled=%s ready=%s",
                publisher.name,
                publisher.enabled,
                publisher.is_ready(),
            )

    def initialize(self) -> bool:
        return self.queue.initialize()

    @staticmethod
    def _build_publishers(
        config: dict[str, Any],
        *,
        bot_token: str,
        channel_id: str,
        telegram_client: TelegramPublisher | None,
    ) -> list[BasePublisher]:
        telegram_cfg = dict(config.get("telegram") or {})
        wordpress_cfg = dict(config.get("wordpress") or {})
        dzen_cfg = dict(config.get("dzen") or {})
        vk_cfg = dict(config.get("vk") or {})
        webhook_cfg = dict(config.get("webhook") or {})

        telegram_enabled = telegram_cfg.get(
            "enabled",
            bool(bot_token and channel_id),
        )
        return [
            TelegramPlatformPublisher(
                enabled=bool(telegram_enabled),
                timeout=int(telegram_cfg.get("timeout", 30) or 30),
                bot_token=str(telegram_cfg.get("bot_token") or bot_token or ""),
                channel_id=str(telegram_cfg.get("channel_id") or channel_id or ""),
                client=telegram_client,
            ),
            WordPressPublisher(
                enabled=bool(wordpress_cfg.get("enabled", False)),
                timeout=int(wordpress_cfg.get("timeout", 30) or 30),
                base_url=str(wordpress_cfg.get("base_url", "") or ""),
                username=str(wordpress_cfg.get("username", "") or ""),
                app_password=str(
                    wordpress_cfg.get("app_password") or wordpress_cfg.get("password") or ""
                ),
                status=str(wordpress_cfg.get("status", "publish") or "publish"),
            ),
            DzenPublisher(
                enabled=bool(dzen_cfg.get("enabled", False)),
                timeout=int(dzen_cfg.get("timeout", 30) or 30),
                channel_id=str(dzen_cfg.get("channel_id", "") or ""),
                api_token=str(dzen_cfg.get("api_token", "") or ""),
                endpoint=str(dzen_cfg.get("endpoint", "") or ""),
            ),
            VKPublisher(
                enabled=bool(vk_cfg.get("enabled", False)),
                timeout=int(vk_cfg.get("timeout", 30) or 30),
                access_token=str(vk_cfg.get("access_token", "") or ""),
                owner_id=str(vk_cfg.get("owner_id", "") or ""),
                from_group=int(vk_cfg.get("from_group", 1) or 1),
                api_version=str(vk_cfg.get("api_version", "5.199") or "5.199"),
            ),
            WebhookPublisher(
                enabled=bool(webhook_cfg.get("enabled", False)),
                timeout=int(webhook_cfg.get("timeout", 30) or 30),
                url=str(webhook_cfg.get("url", "") or ""),
                headers=dict(webhook_cfg.get("headers") or {})
                if isinstance(webhook_cfg.get("headers"), dict)
                else {},
            ),
        ]

    def enabled_publishers(self) -> list[BasePublisher]:
        return [item for item in self.publishers if item.is_ready()]

    def publish(self, publication: Any) -> list[PublicationResult]:
        """
        Enqueue and process publication for all ready platforms.

        Returns one ``PublicationResult`` per attempted platform (aggregated
        across Telegram parts when the text was split).
        """
        payload = PublishPayload.from_publication(publication)
        ready = self.enabled_publishers()
        if not ready:
            self.logger.error("PublisherManager: no ready publishers")
            result = PublicationResult(
                status="failed",
                platform="none",
                error="no ready publishers",
            )
            self.last_results = [result]
            return self.last_results

        for publisher in ready:
            self._enqueue_for_publisher(publisher, payload)

        # Process until queue has no due jobs (releases waiting parts in-order).
        part_budget = max(len(ready) * 8, 40)
        self.process_due(limit=part_budget)

        jobs = self.queue.jobs_for_content(payload.url)
        scoped = self._aggregate_results(jobs)
        self.last_results = scoped
        self.logger.info(
            "PublisherManager: published content=%s results=%s",
            payload.url,
            [item.to_dict() for item in scoped],
        )
        return scoped

    def _enqueue_for_publisher(self, publisher: BasePublisher, payload: PublishPayload) -> None:
        if publisher.name == "telegram":
            self._enqueue_telegram_parts(payload)
            return

        self.queue.enqueue(
            platform=publisher.name,
            content_url=payload.url,
            title=payload.title,
            payload=payload.to_dict(),
            max_attempts=self.max_attempts,
        )

    def _enqueue_telegram_parts(self, payload: PublishPayload) -> None:
        """Split Telegram text before enqueue; one queue item per part."""
        formatted = format_telegram_payload(payload)
        parts = split_telegram_text(formatted)
        parts_total = len(parts)
        parent_id: int | None = None

        for index, part_text in enumerate(parts, start=1):
            part_payload = {
                **payload.to_dict(),
                "text": part_text,
                "preformatted": True,
                "part_index": index,
                "parts_total": parts_total,
                "metadata": {
                    **dict(payload.metadata),
                    "preformatted": True,
                    "part_index": index,
                    "parts_total": parts_total,
                },
            }
            status = "pending" if index == 1 else "waiting_part"
            job_id = self.queue.enqueue(
                platform="telegram",
                content_url=payload.url,
                title=payload.title,
                payload=part_payload,
                max_attempts=self.max_attempts,
                status=status,
                part_index=index,
                parts_total=parts_total,
                parent_publication_id=parent_id,
            )
            if index == 1:
                parent_id = job_id
                self.queue.set_parent_publication_id(job_id, job_id)

    def process_due(self, limit: int = 50) -> list[PublicationResult]:
        """Process pending/retry/unknown queue jobs (releases next Telegram parts)."""
        by_name = {publisher.name: publisher for publisher in self.publishers}
        results: list[PublicationResult] = []
        processed = 0

        while processed < limit:
            due = self.queue.due_jobs(limit=1)
            if not due:
                break
            job = due[0]
            prior_status = job.status
            claimed = self.queue.claim(job.id)
            if claimed is None:
                # Race / already claimed — avoid tight loop on same id.
                processed += 1
                continue
            processed += 1
            result = self._process_claimed(claimed, by_name, prior_status=prior_status)
            results.append(result)

        return results

    def _process_claimed(
        self,
        claimed: QueueItem,
        by_name: dict[str, BasePublisher],
        *,
        prior_status: str = "pending",
    ) -> PublicationResult:
        publisher = by_name.get(claimed.platform)
        if publisher is None or not publisher.is_ready():
            self.retry_manager.handle_failure(
                claimed,
                error=f"publisher unavailable: {claimed.platform}",
                retryable=False,
            )
            return PublicationResult(
                status="failed_permanent",
                platform=claimed.platform,
                error=f"publisher unavailable: {claimed.platform}",
                queue_id=claimed.id,
            )

        payload_data = claimed.payload()
        meta = dict(payload_data.get("metadata") or {})
        if claimed.reply_to_message_id is not None:
            meta["reply_to_message_id"] = claimed.reply_to_message_id
        if payload_data.get("preformatted") or meta.get("preformatted"):
            meta["preformatted"] = True

        payload = PublishPayload(
            title=str(payload_data.get("title", claimed.title) or ""),
            text=str(payload_data.get("text", "") or ""),
            url=str(payload_data.get("url", claimed.content_url) or ""),
            source=str(payload_data.get("source", "") or ""),
            summary=str(payload_data.get("summary", "") or ""),
            image=payload_data.get("image"),
            tags=list(payload_data.get("tags") or []),
            metadata=meta,
        )

        if claimed.platform in SOCIAL_PLATFORMS:
            post = self.social_manager.adapt(payload, claimed.platform)
            payload = PublishPayload(
                title=payload.title,
                text=post.body_with_hashtags,
                url=payload.url,
                source=payload.source,
                summary=payload.summary,
                image=post.images[0] if post.images else payload.image,
                tags=list(payload.tags),
                metadata={
                    **dict(payload.metadata),
                    "social_post": post.to_dict(),
                    "images": post.images,
                    "hashtags": post.hashtags,
                    "alt_text": post.alt_text,
                    "instagram_format": post.format
                    if claimed.platform == "instagram"
                    else payload.metadata.get("instagram_format", ""),
                },
            )

        # Before retrying an uncertain Telegram send, try to confirm delivery.
        if prior_status == "unknown" and claimed.platform == "telegram":
            confirmed = self._confirm_uncertain_or_warn(claimed, payload)
            if confirmed is not None:
                result = PublicationResult(
                    status="published",
                    platform="telegram",
                    url=f"telegram:{confirmed[1]}:{confirmed[0]}",
                    published_at=PublicationResult.now_iso(),
                    message_id=confirmed[0],
                    chat_id=confirmed[1],
                    queue_id=claimed.id,
                )
                self._on_part_published(claimed, result)
                return result

        try:
            result = publisher.publish(payload)
        except PublishError as exc:
            self.logger.error(
                "PublisherManager: %s publish error (%s) retryable=%s uncertain=%s",
                claimed.platform,
                exc,
                exc.retryable,
                getattr(exc, "uncertain", False),
            )
            status = self.retry_manager.handle_failure(
                claimed,
                error=str(exc),
                exc=exc,
            )
            return PublicationResult(
                status=status,
                platform=claimed.platform,
                error=str(exc),
                queue_id=claimed.id,
                retryable=bool(exc.retryable),
                retry_after=getattr(exc, "retry_after", None),
                uncertain=bool(getattr(exc, "uncertain", False)),
            )
        except Exception as exc:  # noqa: BLE001
            self.logger.exception(
                "PublisherManager: %s crashed (%s)",
                claimed.platform,
                exc,
            )
            status = self.retry_manager.handle_failure(
                claimed,
                error=str(exc),
                retryable=True,
            )
            return PublicationResult(
                status=status,
                platform=claimed.platform,
                error=str(exc),
                queue_id=claimed.id,
            )

        result.queue_id = claimed.id
        if result.status == "published":
            self._on_part_published(claimed, result)
        else:
            uncertain = bool(result.uncertain)
            failure_exc: BaseException | None = None
            if uncertain:
                failure_exc = SendUncertainError(result.error or "uncertain send")
            status = self.retry_manager.handle_failure(
                claimed,
                error=result.error or "publish failed",
                duration=result.duration,
                retryable=bool(result.retryable),
                retry_after=result.retry_after,
                uncertain=uncertain,
                exc=failure_exc,
            )
            result.status = status
        return result

    def _confirm_uncertain_or_warn(
        self,
        claimed: QueueItem,
        payload: PublishPayload,
    ) -> tuple[int, str] | None:
        client = self._resolve_telegram_client()
        if client is None:
            self.logger.warning(
                "Cannot confirm prior Telegram send (no client); possible duplicate"
            )
            return None
        confirmed = client.try_confirm_sent_message(
            expected_text=str(payload.text or "")[:200] or None,
            after_message_id=claimed.reply_to_message_id,
        )
        if confirmed is not None:
            self.logger.info(
                "Confirmed prior Telegram send id=%s for queue job %s; skipping resend",
                confirmed,
                claimed.id,
            )
            return confirmed, client.channel_id
        self.logger.warning(
            "possible duplicate: retrying uncertain Telegram send for queue job %s",
            claimed.id,
        )
        return None

    def _resolve_telegram_client(self) -> TelegramPublisher | None:
        if self._telegram_client is not None:
            return self._telegram_client
        for publisher in self.publishers:
            if isinstance(publisher, TelegramPlatformPublisher) and publisher._client is not None:
                return publisher._client
        return None

    def _on_part_published(self, claimed: QueueItem, result: PublicationResult) -> None:
        message_id = result.message_id
        self.queue.mark_published(
            claimed.id,
            result_url=result.url,
            duration=result.duration,
            published_at=result.published_at,
            message_id=message_id,
        )

        parent_id = claimed.parent_publication_id or claimed.id
        parts_total = int(claimed.parts_total or 1)
        part_index = int(claimed.part_index or 1)

        if message_id is not None and part_index < parts_total:
            self.queue.activate_next_part(
                parent_publication_id=parent_id,
                next_part_index=part_index + 1,
                reply_to_message_id=int(message_id),
            )

        # Refresh sibling statuses for aggregate partially_published tracking.
        refreshed = self.queue.get(claimed.id)
        if refreshed is None:
            return
        done, total = self.queue.parts_published_count(refreshed)
        if done < total and parent_id:
            # Annotate parent with progress (parent may itself be a published part).
            parent = self.queue.get(parent_id)
            if parent is not None and parent.part_index == 1 and done < total:
                # Keep part-1 as published; progress lives in last_error of parent
                # only when we want aggregate — use a lightweight note via
                # mark_partially_published on a synthetic sense: update parent's
                # last_error while leaving status published for the sent part.
                # Aggregate status is computed in _aggregate_results.
                self.logger.info(
                    "PublisherManager: partially_published parent=%s parts=%s/%s",
                    parent_id,
                    done,
                    total,
                )

    def _aggregate_results(self, jobs: list[QueueItem]) -> list[PublicationResult]:
        """One result per platform; Telegram parts collapse to aggregate status."""
        by_platform: dict[str, list[QueueItem]] = {}
        for job in jobs:
            by_platform.setdefault(job.platform, []).append(job)

        results: list[PublicationResult] = []
        for platform, items in by_platform.items():
            # Prefer part groups: items sharing parent_publication_id / part_index.
            telegram_parts = [i for i in items if int(i.parts_total or 1) > 1]
            if platform == "telegram" and telegram_parts:
                # Take the latest parent group.
                parents = {(i.parent_publication_id or i.id) for i in telegram_parts}
                parent_id = max(parents)
                group = [
                    i
                    for i in items
                    if (i.parent_publication_id or i.id) == parent_id or i.id == parent_id
                ]
                status = self._group_status(group)
                first = min(group, key=lambda g: g.part_index)
                last_pub = next(
                    (g for g in sorted(group, key=lambda g: g.part_index) if g.message_id),
                    first,
                )
                done = sum(1 for g in group if g.status == "published")
                error = None
                if status == "partially_published":
                    error = f"parts_published={done}/{first.parts_total}"
                else:
                    error = next((g.last_error for g in group if g.last_error), None) or None
                results.append(
                    PublicationResult(
                        status=status if status in _RESULT_STATUSES else "failed",
                        platform=platform,
                        url=last_pub.result_url or first.result_url,
                        published_at=last_pub.published_at or first.published_at,
                        duration=sum(g.duration for g in group),
                        error=error,
                        queue_id=first.id,
                        message_id=first.message_id,
                        chat_id=None,
                    )
                )
                continue

            job = items[-1]
            status = job.status if job.status in _RESULT_STATUSES else "failed"
            results.append(
                PublicationResult(
                    status=status,
                    platform=job.platform,
                    url=job.result_url,
                    published_at=job.published_at,
                    duration=job.duration,
                    error=job.last_error or None,
                    queue_id=job.id,
                    message_id=job.message_id,
                )
            )
        return results

    @staticmethod
    def _group_status(group: list[QueueItem]) -> str:
        statuses = {g.status for g in group}
        if statuses and statuses <= {"published"}:
            return "published"
        if "needs_manual_review" in statuses:
            return "needs_manual_review"
        if "failed_permanent" in statuses:
            return "failed_permanent"
        if "unknown" in statuses:
            return "unknown"
        if "failed" in statuses and not (
            statuses & {"pending", "retry", "waiting_part", "processing"}
        ):
            return "failed"
        if "published" in statuses and statuses & {
            "pending",
            "waiting_part",
            "retry",
            "processing",
            "failed",
            "unknown",
        }:
            return "partially_published"
        if "retry" in statuses:
            return "retry"
        if "pending" in statuses or "waiting_part" in statuses:
            return "pending"
        return next(iter(statuses), "failed")

    def platform_stats(self) -> dict[str, Any]:
        stats = self.queue.platform_stats()
        stats["social"] = self.social_manager.social_stats(stats)
        return stats

    def any_published(self, results: list[PublicationResult] | None = None) -> bool:
        items = results if results is not None else self.last_results
        return any(item.status == "published" for item in items)

    def telegram_published(self, results: list[PublicationResult] | None = None) -> bool:
        items = results if results is not None else self.last_results
        return any(item.platform == "telegram" and item.status == "published" for item in items)

    def drain_retries(self, limit: int = 50) -> list[PublicationResult]:
        """Re-queue eligible ``failed`` jobs and process them."""
        self.queue.drain_retries(limit=limit)
        return self.process_due(limit=limit)
