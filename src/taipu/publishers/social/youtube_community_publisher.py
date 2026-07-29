"""YouTube community publisher adapter."""

from __future__ import annotations

from typing import Any

from taipu.publishers.social.base import SocialPublisher


class YouTubeCommunityPublisher(SocialPublisher):
    """Publish text/image updates to YouTube Community (configured endpoint/API)."""

    name = "youtube_community"
    api_kind = "youtube_community"

    def __init__(
        self,
        enabled: bool = False,
        timeout: int = 30,
        access_token: str = "",
        channel_id: str = "",
        api_base: str = "https://www.googleapis.com/youtube/v3",
        endpoint: str = "",
        **settings: Any,
    ) -> None:
        super().__init__(
            enabled=enabled,
            timeout=timeout,
            access_token=access_token,
            api_base=api_base,
            account_id=channel_id,
            endpoint=endpoint,
            **settings,
        )
        self.channel_id = str(channel_id or "").strip()

    def is_ready(self) -> bool:
        # Community posts usually require a configured gateway endpoint.
        return bool(self.enabled and self.access_token and (self.endpoint or self.channel_id))
