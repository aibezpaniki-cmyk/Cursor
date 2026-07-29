"""Multi-platform publishing layer."""

from __future__ import annotations

from taipu.publishers.base_publisher import BasePublisher, PublicationResult, PublishPayload
from taipu.publishers.dzen_publisher import DzenPublisher
from taipu.publishers.publisher_manager import PublisherManager
from taipu.publishers.queue import PublicationQueue, QueueItem
from taipu.publishers.retry_manager import RetryManager
from taipu.publishers.social import (
    FacebookPublisher,
    InstagramPublisher,
    LinkedInPublisher,
    SocialMediaManager,
    ThreadsPublisher,
    TwitterPublisher,
    YouTubeCommunityPublisher,
)
from taipu.publishers.telegram_publisher import TelegramPlatformPublisher
from taipu.publishers.vk_publisher import VKPublisher
from taipu.publishers.webhook_publisher import WebhookPublisher
from taipu.publishers.wordpress_publisher import WordPressPublisher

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
