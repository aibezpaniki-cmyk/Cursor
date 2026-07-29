"""Social media publishing adapters and SocialMediaManager."""

from __future__ import annotations

from taipu.publishers.social.facebook_publisher import FacebookPublisher
from taipu.publishers.social.formatting import SocialPost, adapt_for_platform
from taipu.publishers.social.instagram_publisher import InstagramPublisher
from taipu.publishers.social.linkedin_publisher import LinkedInPublisher
from taipu.publishers.social.social_media_manager import SocialMediaManager
from taipu.publishers.social.threads_publisher import ThreadsPublisher
from taipu.publishers.social.twitter_publisher import TwitterPublisher
from taipu.publishers.social.youtube_community_publisher import YouTubeCommunityPublisher

__all__ = [
    "FacebookPublisher",
    "InstagramPublisher",
    "LinkedInPublisher",
    "SocialMediaManager",
    "SocialPost",
    "ThreadsPublisher",
    "TwitterPublisher",
    "YouTubeCommunityPublisher",
    "adapt_for_platform",
]
