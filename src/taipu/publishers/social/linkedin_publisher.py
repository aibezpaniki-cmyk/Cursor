"""LinkedInPublisher — professional / business-style posts."""

from __future__ import annotations

from typing import Any

from taipu.publishers.social.base import SocialPublisher


class LinkedInPublisher(SocialPublisher):
    """
    LinkedIn publishing adapter.

    Uses business-style adaptation (headline, takeaways, CTA).
    """

    name = "linkedin"
    api_kind = "linkedin_ugc"

    def __init__(
        self,
        enabled: bool = False,
        timeout: int = 30,
        access_token: str = "",
        author_urn: str = "",
        api_base: str = "https://api.linkedin.com/v2",
        endpoint: str = "",
        **settings: Any,
    ) -> None:
        super().__init__(
            enabled=enabled,
            timeout=timeout,
            access_token=access_token,
            api_base=api_base,
            account_id=author_urn,
            endpoint=endpoint,
            **settings,
        )
        self.author_urn = str(author_urn or "").strip()

    def is_ready(self) -> bool:
        return bool(self.enabled and self.access_token and (self.author_urn or self.endpoint))

    def _send(self, post):  # type: ignore[no-untyped-def]
        if self.endpoint:
            return super()._send(post)
        import requests

        body = {
            "author": self.author_urn,
            "lifecycleState": "PUBLISHED",
            "specificContent": {
                "com.linkedin.ugc.ShareContent": {
                    "shareCommentary": {"text": post.body_with_hashtags},
                    "shareMediaCategory": "NONE",
                }
            },
            "visibility": {"com.linkedin.ugc.MemberNetworkVisibility": "PUBLIC"},
        }
        response = requests.post(
            f"{self.api_base}/ugcPosts",
            json=body,
            headers={
                "Authorization": f"Bearer {self.access_token}",
                "Content-Type": "application/json",
                "X-Restli-Protocol-Version": "2.0.0",
            },
            timeout=self.timeout,
        )
        if response.status_code >= 400:
            raise RuntimeError(f"HTTP {response.status_code}: {response.text[:300]}")
        payload = response.json() if response.content else {}
        return str((payload or {}).get("id") or "")
