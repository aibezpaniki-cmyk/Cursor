"""TwitterPublisher (X) — automatic text shortening."""

from __future__ import annotations

from typing import Any

from taipu.publishers.social.base import SocialPublisher


class TwitterPublisher(SocialPublisher):
    """
    X / Twitter publishing adapter.

    Automatically shortens text to the platform limit before posting.
    """

    name = "twitter"
    api_kind = "twitter_api_v2"

    def __init__(
        self,
        enabled: bool = False,
        timeout: int = 30,
        access_token: str = "",
        api_base: str = "https://api.twitter.com/2",
        endpoint: str = "",
        **settings: Any,
    ) -> None:
        super().__init__(
            enabled=enabled,
            timeout=timeout,
            access_token=access_token,
            api_base=api_base,
            endpoint=endpoint,
            **settings,
        )

    def _send(self, post):  # type: ignore[no-untyped-def]
        if self.endpoint:
            return super()._send(post)
        import requests

        response = requests.post(
            f"{self.api_base}/tweets",
            json={"text": post.body_with_hashtags},
            headers={
                "Authorization": f"Bearer {self.access_token}",
                "Content-Type": "application/json",
            },
            timeout=self.timeout,
        )
        if response.status_code >= 400:
            raise RuntimeError(f"HTTP {response.status_code}: {response.text[:300]}")
        payload = response.json() if response.content else {}
        data = payload.get("data") if isinstance(payload, dict) else {}
        tweet_id = str((data or {}).get("id") or "")
        return f"https://x.com/i/web/status/{tweet_id}" if tweet_id else ""
