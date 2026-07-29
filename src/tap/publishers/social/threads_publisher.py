"""ThreadsPublisher — long-form text adaptation for Threads."""

from __future__ import annotations

from typing import Any

from tap.publishers.social.base import SocialPublisher


class ThreadsPublisher(SocialPublisher):
    """
    Threads publishing adapter.

    Automatically adapts long article text into a Threads-friendly chunk
    (summary-first, hard limit).
    """

    name = "threads"
    api_kind = "threads_api"

    def __init__(
        self,
        enabled: bool = False,
        timeout: int = 30,
        access_token: str = "",
        threads_user_id: str = "",
        api_base: str = "https://graph.threads.net/v1.0",
        endpoint: str = "",
        **settings: Any,
    ) -> None:
        super().__init__(
            enabled=enabled,
            timeout=timeout,
            access_token=access_token,
            api_base=api_base,
            account_id=threads_user_id,
            endpoint=endpoint,
            **settings,
        )
        self.threads_user_id = str(threads_user_id or "").strip()

    def is_ready(self) -> bool:
        return bool(
            self.enabled and self.access_token and (self.threads_user_id or self.endpoint)
        )

    def _send(self, post):  # type: ignore[no-untyped-def]
        if self.endpoint:
            return super()._send(post)
        import requests

        create = requests.post(
            f"{self.api_base}/{self.threads_user_id}/threads",
            data={
                "media_type": "TEXT",
                "text": post.body_with_hashtags,
                "access_token": self.access_token,
            },
            timeout=self.timeout,
        )
        if create.status_code >= 400:
            raise RuntimeError(f"HTTP {create.status_code}: {create.text[:300]}")
        creation = create.json() if create.content else {}
        creation_id = str((creation or {}).get("id") or "")
        if not creation_id:
            return ""
        publish = requests.post(
            f"{self.api_base}/{self.threads_user_id}/threads_publish",
            data={"creation_id": creation_id, "access_token": self.access_token},
            timeout=self.timeout,
        )
        if publish.status_code >= 400:
            raise RuntimeError(f"HTTP {publish.status_code}: {publish.text[:300]}")
        data = publish.json() if publish.content else {}
        return str((data or {}).get("id") or creation_id)
