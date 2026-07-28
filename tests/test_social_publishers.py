"""Unit tests for Stage 18 social media publishers."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from publishers.base_publisher import PublishPayload
from publishers.publisher_manager import PublisherManager
from publishers.social.facebook_publisher import FacebookPublisher
from publishers.social.formatting import (
    PLATFORM_LIMITS,
    adapt_for_platform,
    build_hashtags,
    choose_instagram_format,
    linkedin_business_style,
    select_images,
    truncate_text,
)
from publishers.social.instagram_publisher import InstagramPublisher
from publishers.social.linkedin_publisher import LinkedInPublisher
from publishers.social.social_media_manager import SOCIAL_PLATFORMS, SocialMediaManager
from publishers.social.threads_publisher import ThreadsPublisher
from publishers.social.twitter_publisher import TwitterPublisher
from publishers.social.youtube_community_publisher import YouTubeCommunityPublisher


def _payload(**kwargs) -> PublishPayload:
    defaults = {
        "title": "OpenAI launches new model",
        "text": (
            "OpenAI announced a major update for developers. "
            "The release improves reasoning and reduces latency for production apps. "
            "Teams can migrate gradually with a compatibility layer."
        ),
        "url": "https://example.com/openai-update",
        "summary": "OpenAI ships a faster reasoning model for production teams.",
        "image": "https://cdn.example.com/cover.jpg",
        "tags": ["ai", "openai"],
        "metadata": {
            "images": [
                "https://cdn.example.com/a.jpg",
                "https://cdn.example.com/b.jpg",
            ],
            "keywords": ["technology", "llm"],
        },
    }
    defaults.update(kwargs)
    return PublishPayload(**defaults)


class FormattingTests(unittest.TestCase):
    def test_truncate_text(self) -> None:
        self.assertEqual(truncate_text("hello", 10), "hello")
        shortened = truncate_text("abcdefghijklmnopqrstuvwxyz", 10)
        self.assertLessEqual(len(shortened), 10)
        self.assertTrue(shortened.endswith("…"))

    def test_hashtags(self) -> None:
        tags = build_hashtags(_payload(), limit=5)
        self.assertTrue(any(t.startswith("#") for t in tags))
        self.assertTrue(any("openai" in t.lower() for t in tags))

    def test_select_images(self) -> None:
        images = select_images(_payload(), max_images=2)
        self.assertEqual(len(images), 2)
        self.assertTrue(all(item.startswith("https://") for item in images))

    def test_instagram_format_choice(self) -> None:
        self.assertEqual(
            choose_instagram_format([], {"instagram_format": "reels"}),
            "reels",
        )
        self.assertEqual(
            choose_instagram_format(
                ["https://a.jpg", "https://b.jpg"],
                {},
            ),
            "carousel",
        )
        self.assertEqual(
            choose_instagram_format(["https://a.jpg"], {}),
            "single_image",
        )
        self.assertEqual(choose_instagram_format([], {"video": True}), "reels")

    def test_linkedin_business_style(self) -> None:
        text = linkedin_business_style(
            "Market Update",
            "Companies are adopting AI tooling across operations. "
            "Leaders should prioritize measurable outcomes and governance.",
            "https://example.com/x",
        )
        self.assertIn("Key takeaways:", text)
        self.assertIn("Read more:", text)
        self.assertIn("#Business", text)

    def test_adapt_platforms(self) -> None:
        payload = _payload()
        tw = adapt_for_platform(payload, "twitter")
        self.assertLessEqual(len(tw.text), PLATFORM_LIMITS["twitter"])
        self.assertEqual(tw.style, "x_short")

        long_payload = _payload(
            summary="",
            text=("Long form body about industry trends. " * 40),
        )
        th = adapt_for_platform(long_payload, "threads")
        self.assertLessEqual(len(th.text), PLATFORM_LIMITS["threads"])
        self.assertEqual(th.style, "threads_longform")

        ig = adapt_for_platform(payload, "instagram")
        self.assertEqual(ig.format, "carousel")
        self.assertTrue(ig.hashtags)
        self.assertTrue(ig.alt_text)
        self.assertTrue(ig.caption)

        li = adapt_for_platform(payload, "linkedin")
        self.assertEqual(li.style, "business")
        self.assertIn("Key takeaways:", li.text)


class PublisherAdapterTests(unittest.TestCase):
    def test_disabled_publishers(self) -> None:
        for cls in (
            InstagramPublisher,
            FacebookPublisher,
            ThreadsPublisher,
            TwitterPublisher,
            LinkedInPublisher,
            YouTubeCommunityPublisher,
        ):
            pub = cls(enabled=False)
            self.assertFalse(pub.is_ready())

    def test_instagram_ready_and_adapt(self) -> None:
        pub = InstagramPublisher(
            enabled=True,
            access_token="tok",
            ig_user_id="ig",
        )
        self.assertTrue(pub.is_ready())
        post = pub.adapt(_payload())
        self.assertEqual(post.platform, "instagram")
        self.assertIn(post.format, {"single_image", "carousel", "reels", "caption"})
        self.assertTrue(post.alt_text)
        self.assertTrue(post.hashtags)

    def test_twitter_shortens(self) -> None:
        pub = TwitterPublisher(enabled=True, access_token="tok", endpoint="https://x.test")
        post = pub.adapt(
            _payload(
                summary="",
                title="",
                text="word " * 100,
                url="",
            )
        )
        self.assertLessEqual(len(post.text), 280)

    def test_linkedin_style_adapt(self) -> None:
        pub = LinkedInPublisher(
            enabled=True,
            access_token="tok",
            author_urn="urn:li:person:1",
        )
        post = pub.adapt(_payload(text="breaking news about enterprise adoption!!!"))
        self.assertEqual(post.style, "business")
        self.assertIn("Key takeaways:", post.text)


class SocialMediaManagerTests(unittest.TestCase):
    def test_build_and_stats(self) -> None:
        mgr = SocialMediaManager(
            config={
                "instagram": {
                    "enabled": True,
                    "access_token": "t",
                    "ig_user_id": "1",
                },
                "twitter": {"enabled": False},
            }
        )
        names = {item.name for item in mgr.publishers}
        self.assertEqual(names, set(SOCIAL_PLATFORMS))
        ready = mgr.enabled_publishers()
        self.assertEqual([item.name for item in ready], ["instagram"])

        post = mgr.adapt(_payload(), "twitter")
        self.assertEqual(post.platform, "twitter")
        self.assertLessEqual(len(post.text), 280)

        stats = mgr.social_stats({"platforms": {}})
        self.assertEqual(set(stats.keys()), set(SOCIAL_PLATFORMS))
        self.assertIn("success_rate", stats["instagram"])

    def test_publisher_manager_social_stats(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pm = PublisherManager(
                publishers_config={
                    "telegram": {"enabled": False},
                    "instagram": {
                        "enabled": True,
                        "access_token": "t",
                        "ig_user_id": "1",
                    },
                },
                queue_db_path=Path(tmp) / "queue.db",
            )
            self.assertTrue(pm.initialize())
            stats = pm.platform_stats()
            self.assertIn("social", stats)
            self.assertIn("instagram", stats["social"])
            self.assertTrue(
                any(item.name == "instagram" for item in pm.publishers)
            )


if __name__ == "__main__":
    unittest.main()
