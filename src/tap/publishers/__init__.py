"""Multi-platform publishing layer."""

from __future__ import annotations

from tap.publishers.base_publisher import BasePublisher, PublicationResult, PublishPayload
from tap.publishers.dzen_publisher import DzenPublisher
from tap.publishers.publisher_manager import PublisherManager
from tap.publishers.queue import PublicationQueue, QueueItem
from tap.publishers.retry_manager import RetryManager
from tap.publishers.social import (
    FacebookPublisher,
    InstagramPublisher,
    LinkedInPublisher,
    SocialMediaManager,
    ThreadsPublisher,
    TwitterPublisher,
    YouTubeCommunityPublisher,
)
from tap.publishers.telegram_publisher import TelegramPlatformPublisher
from tap.publishers.vk_publisher import VKPublisher
from tap.publishers.webhook_publisher import WebhookPublisher
from tap.publishers.wordpress_publisher import WordPressPublisher

__all__ = [
    "BasePublisher",
    "DzenPublisher",
    "FacebookPublisher",
    "InstagramPublisher",
    "LinkedInPublisher",
    "PublicationQueue",
    "PublicationResult",
    "PublishPayload",
    "PublisherManager",
    "QueueItem",
    "RetryManager",
    "SocialMediaManager",
    "TelegramPlatformPublisher",
    "ThreadsPublisher",
    "TwitterPublisher",
    "VKPublisher",
    "WebhookPublisher",
    "WordPressPublisher",
    "YouTubeCommunityPublisher",
]
