"""Social media publishing adapters and SocialMediaManager."""

from __future__ import annotations

from publishers.social.facebook_publisher import FacebookPublisher
from publishers.social.formatting import SocialPost, adapt_for_platform
from publishers.social.instagram_publisher import InstagramPublisher
from publishers.social.linkedin_publisher import LinkedInPublisher
from publishers.social.social_media_manager import SocialMediaManager
from publishers.social.threads_publisher import ThreadsPublisher
from publishers.social.twitter_publisher import TwitterPublisher
from publishers.social.youtube_community_publisher import YouTubeCommunityPublisher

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
