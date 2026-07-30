"""DzenPublisher — interface / abstraction stub for Yandex Dzen."""

from __future__ import annotations

import time
from typing import Any

from taipu.publishers.base_publisher import BasePublisher, PublicationResult, PublishPayload


class DzenPublisher(BasePublisher):
    """
    Prepared interface for future Dzen publishing.

    Official public write API is limited; this adapter keeps a stable
    contract and returns a clear failure until credentials / transport
    are configured.
    """

    name = "dzen"

    def __init__(
        self,
        enabled: bool = False,
        timeout: int = 30,
        channel_id: str = "",
        api_token: str = "",
        endpoint: str = "",
        **settings: Any,
    ) -> None:
        super().__init__(enabled=enabled, timeout=timeout, **settings)
        self.channel_id = str(channel_id or "").strip()
        self.api_token = str(api_token or "").strip()
        self.endpoint = str(endpoint or "").strip()

    def is_ready(self) -> bool:
        # Ready only when explicitly configured with endpoint + token.
        return bool(self.enabled and self.endpoint and self.api_token)

    def publish(self, payload: PublishPayload) -> PublicationResult:
        started = time.perf_counter()
        if not self.enabled:
            return PublicationResult(
                status="failed",
                platform=self.name,
                duration=time.perf_counter() - started,
                error="dzen publisher disabled",
            )
        if not self.is_ready():
            self.logger.warning(
                "DzenPublisher: abstraction only — configure endpoint/api_token "
                "to enable real publishing"
            )
            return PublicationResult(
                status="failed",
                platform=self.name,
                duration=time.perf_counter() - started,
                error=(
                    "dzen publisher interface is prepared but not fully configured "
                    "(set endpoint + api_token)"
                ),
            )

        # Optional generic POST transport for future/custom Dzen gateways.
        import requests

        body = {
            "title": payload.title,
            "text": payload.text or payload.summary,
            "url": payload.url,
            "channel_id": self.channel_id,
            "tags": list(payload.tags),
            "metadata": dict(payload.metadata),
        }
        headers = {
            "Authorization": f"Bearer {self.api_token}",
            "Content-Type": "application/json",
        }
        try:
            response = requests.post(
                self.endpoint,
                json=body,
                headers=headers,
                timeout=self.timeout,
            )
        except Exception as exc:  # noqa: BLE001
            return PublicationResult(
                status="failed",
                platform=self.name,
                duration=time.perf_counter() - started,
                error=str(exc),
            )
        duration = time.perf_counter() - started
        if response.status_code >= 400:
            return PublicationResult(
                status="failed",
                platform=self.name,
                duration=duration,
                error=f"HTTP {response.status_code}: {response.text[:300]}",
            )
        result_url = ""
        try:
            data = response.json()
            if isinstance(data, dict):
                result_url = str(data.get("url") or data.get("link") or "")
        except ValueError:
            result_url = ""
        return PublicationResult(
            status="published",
            platform=self.name,
            url=result_url,
            published_at=PublicationResult.now_iso(),
            duration=duration,
        )
