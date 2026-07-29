"""Social media publishing adapters and SocialMediaManager."""

from __future__ import annotations

from tap.publishers.social.facebook_publisher import FacebookPublisher
from tap.publishers.social.formatting import SocialPost, adapt_for_platform
from tap.publishers.social.instagram_publisher import InstagramPublisher
from tap.publishers.social.linkedin_publisher import LinkedInPublisher
from tap.publishers.social.social_media_manager import SocialMediaManager
from tap.publishers.social.threads_publisher import ThreadsPublisher
from tap.publishers.social.twitter_publisher import TwitterPublisher
from tap.publishers.social.youtube_community_publisher import YouTubeCommunityPublisher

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
