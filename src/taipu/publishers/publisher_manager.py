"""PublisherManager — multi-platform publish orchestration with queue + retry."""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path
from typing import Any

from taipu.clients.telegram_client import TelegramPublisher
from taipu.errors import PublishError
from taipu.logger import get_logger
from taipu.paths import resolve_project_root
from taipu.publishers.base_publisher import (
    BasePublisher,
    PublicationResult,
    PublishPayload,
)
from taipu.publishers.dzen_publisher import DzenPublisher
from taipu.publishers.queue import PublicationQueue
from taipu.publishers.retry_manager import RetryManager
from taipu.publishers.social.social_media_manager import SOCIAL_PLATFORMS, SocialMediaManager
from taipu.publishers.telegram_publisher import TelegramPlatformPublisher
from taipu.publishers.vk_publisher import VKPublisher
from taipu.publishers.webhook_publisher import WebhookPublisher
from taipu.publishers.wordpress_publisher import WordPressPublisher


class PublisherManager:
    """
    Receive ready content and publish to all enabled platforms.

    Uses ``queue.db`` states: pending → processing → published|retry|failed.
    Social networks are adapted through ``SocialMediaManager``.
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

        if publishers is not None:
            self.publishers: list[BasePublisher] = list(publishers)
        else:
            classic = self._build_publishers(
                self.publishers_config,
                bot_token=bot_token,
                channel_id=channel_id,
                telegram_client=telegram_client,
            )
            # Avoid duplicate platform names if social already included.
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

        # Telegram defaults to enabled when bot credentials exist.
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

        Returns one ``PublicationResult`` per attempted platform.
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
            self.queue.enqueue(
                platform=publisher.name,
                content_url=payload.url,
                title=payload.title,
                payload=payload.to_dict(),
                max_attempts=self.max_attempts,
            )

        self.process_due(limit=max(len(ready) * 3, 20))
        jobs = self.queue.jobs_for_content(payload.url)
        # Take the latest job per platform for this content url
        latest: dict[str, Any] = {}
        for job in jobs:
            latest[job.platform] = job
        scoped = [
            PublicationResult(
                status=job.status
                if job.status in {"published", "failed", "retry", "pending"}
                else "failed",
                platform=job.platform,
                url=job.result_url,
                published_at=job.published_at,
                duration=job.duration,
                error=job.last_error or None,
                queue_id=job.id,
            )
            for job in latest.values()
        ]
        self.last_results = scoped
        self.logger.info(
            "PublisherManager: published content=%s results=%s",
            payload.url,
            [item.to_dict() for item in scoped],
        )
        return scoped

    def process_due(self, limit: int = 50) -> list[PublicationResult]:
        """Process pending/retry queue jobs."""
        by_name = {publisher.name: publisher for publisher in self.publishers}
        results: list[PublicationResult] = []
        for job in self.queue.due_jobs(limit=limit):
            claimed = self.queue.claim(job.id)
            if claimed is None:
                continue
            publisher = by_name.get(claimed.platform)
            if publisher is None or not publisher.is_ready():
                self.retry_manager.handle_failure(
                    claimed,
                    error=f"publisher unavailable: {claimed.platform}",
                )
                results.append(
                    PublicationResult(
                        status="failed",
                        platform=claimed.platform,
                        error=f"publisher unavailable: {claimed.platform}",
                        queue_id=claimed.id,
                    )
                )
                continue

            payload_data = claimed.payload()
            payload = PublishPayload(
                title=str(payload_data.get("title", claimed.title) or ""),
                text=str(payload_data.get("text", "") or ""),
                url=str(payload_data.get("url", claimed.content_url) or ""),
                source=str(payload_data.get("source", "") or ""),
                summary=str(payload_data.get("summary", "") or ""),
                image=payload_data.get("image"),
                tags=list(payload_data.get("tags") or []),
                metadata=dict(payload_data.get("metadata") or {}),
            )
            # Social platforms: adapt format/text/hashtags/images before API call.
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
            try:
                result = publisher.publish(payload)
            except PublishError as exc:
                self.logger.error(
                    "PublisherManager: %s publish error (%s) retryable=%s",
                    claimed.platform,
                    exc,
                    exc.retryable,
                )
                status = self.retry_manager.handle_failure(
                    claimed,
                    error=str(exc),
                    exc=exc,
                )
                results.append(
                    PublicationResult(
                        status=status,
                        platform=claimed.platform,
                        error=str(exc),
                        queue_id=claimed.id,
                        retryable=bool(exc.retryable),
                        retry_after=getattr(exc, "retry_after", None),
                    )
                )
                continue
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
                results.append(
                    PublicationResult(
                        status=status,
                        platform=claimed.platform,
                        error=str(exc),
                        queue_id=claimed.id,
                    )
                )
                continue

            result.queue_id = claimed.id
            if result.status == "published":
                self.queue.mark_published(
                    claimed.id,
                    result_url=result.url,
                    duration=result.duration,
                    published_at=result.published_at,
                )
            else:
                status = self.retry_manager.handle_failure(
                    claimed,
                    error=result.error or "publish failed",
                    duration=result.duration,
                    retryable=bool(result.retryable),
                    retry_after=result.retry_after,
                )
                result.status = status
            results.append(result)
        return results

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
