"""Base helpers for social network publishers."""

from __future__ import annotations

import time
from typing import Any

import requests

from tap.logger import get_logger
from tap.publishers.base_publisher import BasePublisher, PublicationResult, PublishPayload
from tap.publishers.social.formatting import SocialPost, adapt_for_platform


class SocialPublisher(BasePublisher):
    """
    Common social publisher behavior.

    Adapts payload via formatting helpers, then posts to a configured API
    endpoint when credentials are present.
    """

    name = "social"
    api_kind = "generic"

    def __init__(
        self,
        enabled: bool = False,
        timeout: int = 30,
        access_token: str = "",
        api_base: str = "",
        account_id: str = "",
        endpoint: str = "",
        **settings: Any,
    ) -> None:
        super().__init__(enabled=enabled, timeout=timeout, **settings)
        self.access_token = str(access_token or "").strip()
        self.api_base = str(api_base or "").rstrip("/")
        self.account_id = str(account_id or "").strip()
        self.endpoint = str(endpoint or "").strip()
        self.social_logger = get_logger()

    def is_ready(self) -> bool:
        return bool(self.enabled and self.access_token and (self.endpoint or self.api_base))

    def adapt(self, payload: PublishPayload) -> SocialPost:
        return adapt_for_platform(payload, self.name)

    def publish(self, payload: PublishPayload) -> PublicationResult:
        started = time.perf_counter()
        post = self.adapt(payload)
        if not self.enabled:
            return PublicationResult(
                status="failed",
                platform=self.name,
                duration=time.perf_counter() - started,
                error=f"{self.name} publisher disabled",
            )
        if not self.is_ready():
            return PublicationResult(
                status="failed",
                platform=self.name,
                duration=time.perf_counter() - started,
                error=(
                    f"{self.name} publisher is not fully configured "
                    "(access_token + api_base/endpoint required)"
                ),
            )
        try:
            result_url = self._send(post)
        except Exception as exc:  # noqa: BLE001
            return PublicationResult(
                status="failed",
                platform=self.name,
                duration=time.perf_counter() - started,
                error=str(exc),
            )
        return PublicationResult(
            status="published",
            platform=self.name,
            url=result_url or "",
            published_at=PublicationResult.now_iso(),
            duration=time.perf_counter() - started,
        )

    def _send(self, post: SocialPost) -> str:
        """POST adapted social content to the configured API."""
        url = self.endpoint or f"{self.api_base}/publish"
        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json",
        }
        body = {
            "platform": self.name,
            "api_kind": self.api_kind,
            "account_id": self.account_id,
            "post": post.to_dict(),
        }
        response = requests.post(
            url,
            json=body,
            headers=headers,
            timeout=self.timeout,
        )
        if response.status_code >= 400:
            raise RuntimeError(
                f"HTTP {response.status_code}: {response.text[:300]}"
            )
        try:
            data = response.json()
        except ValueError:
            return ""
        if isinstance(data, dict):
            return str(data.get("url") or data.get("permalink") or data.get("id") or "")
        return ""
