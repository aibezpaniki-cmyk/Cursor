"""SocialMediaManager — adapt and publish across social networks."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from tap.logger import get_logger
from tap.publishers.base_publisher import BasePublisher, PublicationResult, PublishPayload
from tap.publishers.social.facebook_publisher import FacebookPublisher
from tap.publishers.social.formatting import SocialPost, adapt_for_platform
from tap.publishers.social.instagram_publisher import InstagramPublisher
from tap.publishers.social.linkedin_publisher import LinkedInPublisher
from tap.publishers.social.threads_publisher import ThreadsPublisher
from tap.publishers.social.twitter_publisher import TwitterPublisher
from tap.publishers.social.youtube_community_publisher import YouTubeCommunityPublisher

SOCIAL_PLATFORMS = (
    "instagram",
    "facebook",
    "threads",
    "twitter",
    "linkedin",
    "youtube_community",
)


class SocialMediaManager:
    """
    Automatically:

    - choose publication format
    - adapt text per platform
    - enforce length limits
    - generate hashtags
    - select images
    - publish via the matching social API adapter
    """

    def __init__(
        self,
        config: dict[str, Any] | None = None,
        publishers: Iterable[BasePublisher] | None = None,
    ) -> None:
        self.logger = get_logger()
        self.config = dict(config or {})
        if publishers is not None:
            self.publishers: list[BasePublisher] = list(publishers)
        else:
            self.publishers = self.build_publishers(self.config)
        self.last_posts: dict[str, SocialPost] = {}
        self.last_results: list[PublicationResult] = []

    @staticmethod
    def build_publishers(config: dict[str, Any]) -> list[BasePublisher]:
        """Build social adapters from PUBLISHERS config sections."""
        instagram = dict(config.get("instagram") or {})
        facebook = dict(config.get("facebook") or {})
        threads = dict(config.get("threads") or {})
        twitter = dict(config.get("twitter") or {})
        linkedin = dict(config.get("linkedin") or {})
        youtube = dict(config.get("youtube_community") or {})

        return [
            InstagramPublisher(
                enabled=bool(instagram.get("enabled", False)),
                timeout=int(instagram.get("timeout", 30) or 30),
                access_token=str(instagram.get("access_token", "") or ""),
                ig_user_id=str(
                    instagram.get("ig_user_id") or instagram.get("account_id") or ""
                ),
                api_base=str(
                    instagram.get("api_base", "https://graph.facebook.com/v19.0") or ""
                ),
                endpoint=str(instagram.get("endpoint", "") or ""),
            ),
            FacebookPublisher(
                enabled=bool(facebook.get("enabled", False)),
                timeout=int(facebook.get("timeout", 30) or 30),
                access_token=str(facebook.get("access_token", "") or ""),
                page_id=str(facebook.get("page_id") or facebook.get("account_id") or ""),
                api_base=str(
                    facebook.get("api_base", "https://graph.facebook.com/v19.0") or ""
                ),
                endpoint=str(facebook.get("endpoint", "") or ""),
            ),
            ThreadsPublisher(
                enabled=bool(threads.get("enabled", False)),
                timeout=int(threads.get("timeout", 30) or 30),
                access_token=str(threads.get("access_token", "") or ""),
                threads_user_id=str(
                    threads.get("threads_user_id") or threads.get("account_id") or ""
                ),
                api_base=str(
                    threads.get("api_base", "https://graph.threads.net/v1.0") or ""
                ),
                endpoint=str(threads.get("endpoint", "") or ""),
            ),
            TwitterPublisher(
                enabled=bool(twitter.get("enabled", False)),
                timeout=int(twitter.get("timeout", 30) or 30),
                access_token=str(twitter.get("access_token", "") or ""),
                api_base=str(twitter.get("api_base", "https://api.twitter.com/2") or ""),
                endpoint=str(twitter.get("endpoint", "") or ""),
            ),
            LinkedInPublisher(
                enabled=bool(linkedin.get("enabled", False)),
                timeout=int(linkedin.get("timeout", 30) or 30),
                access_token=str(linkedin.get("access_token", "") or ""),
                author_urn=str(
                    linkedin.get("author_urn") or linkedin.get("account_id") or ""
                ),
                api_base=str(
                    linkedin.get("api_base", "https://api.linkedin.com/v2") or ""
                ),
                endpoint=str(linkedin.get("endpoint", "") or ""),
            ),
            YouTubeCommunityPublisher(
                enabled=bool(youtube.get("enabled", False)),
                timeout=int(youtube.get("timeout", 30) or 30),
                access_token=str(youtube.get("access_token", "") or ""),
                channel_id=str(
                    youtube.get("channel_id") or youtube.get("account_id") or ""
                ),
                api_base=str(
                    youtube.get("api_base", "https://www.googleapis.com/youtube/v3")
                    or ""
                ),
                endpoint=str(youtube.get("endpoint", "") or ""),
            ),
        ]

    def enabled_publishers(self) -> list[BasePublisher]:
        return [item for item in self.publishers if item.is_ready()]

    def choose_format(self, payload: PublishPayload, platform: str) -> str:
        post = adapt_for_platform(payload, platform)
        return post.format

    def adapt(self, payload: PublishPayload, platform: str) -> SocialPost:
        """Adapt text/images/hashtags/length for one platform."""
        post = adapt_for_platform(payload, platform)
        self.last_posts[platform] = post
        self.logger.info(
            "SocialMediaManager: adapted platform=%s format=%s chars=%s images=%s hashtags=%s",
            platform,
            post.format,
            len(post.body_with_hashtags),
            len(post.images),
            len(post.hashtags),
        )
        return post

    def adapt_all(self, payload: PublishPayload) -> dict[str, SocialPost]:
        posts: dict[str, SocialPost] = {}
        for publisher in self.enabled_publishers():
            posts[publisher.name] = self.adapt(payload, publisher.name)
        self.last_posts = posts
        return posts

    def publish(self, publication: Any) -> list[PublicationResult]:
        """Adapt and publish to all ready social networks."""
        payload = PublishPayload.from_publication(publication)
        ready = self.enabled_publishers()
        if not ready:
            self.logger.info("SocialMediaManager: no ready social publishers")
            self.last_results = []
            return []

        results: list[PublicationResult] = []
        for publisher in ready:
            post = self.adapt(payload, publisher.name)
            adapted_payload = PublishPayload(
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
                    "instagram_format": post.format if publisher.name == "instagram" else "",
                    "images": post.images,
                    "hashtags": post.hashtags,
                    "alt_text": post.alt_text,
                },
            )
            try:
                result = publisher.publish(adapted_payload)
            except Exception as exc:  # noqa: BLE001
                self.logger.exception(
                    "SocialMediaManager: %s failed (%s)",
                    publisher.name,
                    exc,
                )
                result = PublicationResult(
                    status="failed",
                    platform=publisher.name,
                    error=str(exc),
                )
            results.append(result)
            self.logger.info(
                "SocialMediaManager: platform=%s status=%s duration=%.3fs",
                result.platform,
                result.status,
                result.duration,
            )
        self.last_results = results
        return results

    def social_stats(self, platform_stats: dict[str, Any]) -> dict[str, Any]:
        """Extract per-network stats from queue platform_stats payload."""
        platforms = dict(platform_stats.get("platforms") or {})
        social: dict[str, Any] = {}
        for name in SOCIAL_PLATFORMS:
            values = platforms.get(name) or {
                "published": 0,
                "failed": 0,
                "pending": 0,
                "retry": 0,
                "processing": 0,
                "avg_duration": 0.0,
            }
            published = int(values.get("published", 0) or 0)
            failed = int(values.get("failed", 0) or 0)
            total = published + failed
            social[name] = {
                **values,
                "success_rate": round((published / total) * 100.0, 2) if total else 0.0,
            }
        return social
