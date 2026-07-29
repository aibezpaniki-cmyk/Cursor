"""InstagramPublisher — Graph API oriented adapter."""

from __future__ import annotations

from typing import Any

from tap.publishers.social.base import SocialPublisher
from tap.publishers.social.formatting import SocialPost


class InstagramPublisher(SocialPublisher):
    """
    Instagram publishing adapter.

    Supports:
    - Single Image
    - Carousel
    - Caption
    - Alt Text
    - Hashtags
    - Reels (interface / format selection)
    """

    name = "instagram"
    api_kind = "instagram_graph"

    def __init__(
        self,
        enabled: bool = False,
        timeout: int = 30,
        access_token: str = "",
        ig_user_id: str = "",
        api_base: str = "https://graph.facebook.com/v19.0",
        endpoint: str = "",
        **settings: Any,
    ) -> None:
        super().__init__(
            enabled=enabled,
            timeout=timeout,
            access_token=access_token,
            api_base=api_base,
            account_id=ig_user_id,
            endpoint=endpoint,
            **settings,
        )
        self.ig_user_id = str(ig_user_id or "").strip()

    def is_ready(self) -> bool:
        return bool(self.enabled and self.access_token and (self.ig_user_id or self.endpoint))

    def _send(self, post: SocialPost) -> str:
        post.metadata = {
            **dict(post.metadata),
            "single_image": post.format == "single_image",
            "carousel": post.format == "carousel",
            "caption": True,
            "alt_text": bool(post.alt_text),
            "hashtags": list(post.hashtags),
            "reels": post.format == "reels",
            "reels_interface": True,
        }
        if post.format == "reels":
            self.social_logger.info(
                "InstagramPublisher: Reels interface selected "
                "(caption/hashtags/alt_text ready)"
            )
        if self.endpoint:
            return super()._send(post)
        if not self.ig_user_id:
            raise RuntimeError("ig_user_id is required for Instagram Graph publishing")

        import requests

        media_url = f"{self.api_base}/{self.ig_user_id}/media"
        params: dict[str, Any] = {
            "access_token": self.access_token,
            "caption": post.body_with_hashtags,
        }
        if post.format == "carousel" and len(post.images) >= 2:
            params["media_type"] = "CAROUSEL"
            params["children"] = ",".join(post.images[:10])
        elif post.format == "reels":
            params["media_type"] = "REELS"
            if post.images:
                params["video_url"] = post.images[0]
        elif post.images:
            params["image_url"] = post.images[0]
        if post.alt_text:
            params["alt_text"] = post.alt_text

        create = requests.post(media_url, data=params, timeout=self.timeout)
        if create.status_code >= 400:
            raise RuntimeError(
                f"media create HTTP {create.status_code}: {create.text[:300]}"
            )
        creation = create.json() if create.content else {}
        creation_id = str((creation or {}).get("id") or "")
        if not creation_id:
            return str((creation or {}).get("uri") or "")

        publish = requests.post(
            f"{self.api_base}/{self.ig_user_id}/media_publish",
            data={"creation_id": creation_id, "access_token": self.access_token},
            timeout=self.timeout,
        )
        if publish.status_code >= 400:
            raise RuntimeError(
                f"media publish HTTP {publish.status_code}: {publish.text[:300]}"
            )
        data = publish.json() if publish.content else {}
        media_id = str((data or {}).get("id") or creation_id)
        return f"instagram://media/{media_id}"
