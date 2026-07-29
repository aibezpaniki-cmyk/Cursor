"""FacebookPublisher — Pages Graph API adapter."""

from __future__ import annotations

from typing import Any

from taipu.publishers.social.base import SocialPublisher


class FacebookPublisher(SocialPublisher):
    """Publish to a Facebook Page feed."""

    name = "facebook"
    api_kind = "facebook_graph"

    def __init__(
        self,
        enabled: bool = False,
        timeout: int = 30,
        access_token: str = "",
        page_id: str = "",
        api_base: str = "https://graph.facebook.com/v19.0",
        endpoint: str = "",
        **settings: Any,
    ) -> None:
        super().__init__(
            enabled=enabled,
            timeout=timeout,
            access_token=access_token,
            api_base=api_base,
            account_id=page_id,
            endpoint=endpoint,
            **settings,
        )
        self.page_id = str(page_id or "").strip()

    def is_ready(self) -> bool:
        return bool(self.enabled and self.access_token and (self.page_id or self.endpoint))

    def _send(self, post):  # type: ignore[no-untyped-def]
        if self.endpoint:
            return super()._send(post)
        import requests

        url = f"{self.api_base}/{self.page_id}/feed"
        data: dict[str, Any] = {
            "message": post.body_with_hashtags,
            "access_token": self.access_token,
        }
        if post.url:
            data["link"] = post.url
        response = requests.post(url, data=data, timeout=self.timeout)
        if response.status_code >= 400:
            raise RuntimeError(f"HTTP {response.status_code}: {response.text[:300]}")
        payload = response.json() if response.content else {}
        post_id = str((payload or {}).get("id") or "")
        return f"https://facebook.com/{post_id}" if post_id else ""
