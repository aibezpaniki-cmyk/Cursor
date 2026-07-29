"""WebhookPublisher — n8n / Make / Zapier / generic webhook integration."""

from __future__ import annotations

import time
from typing import Any

import requests

from taipu.publishers.base_publisher import BasePublisher, PublicationResult, PublishPayload


class WebhookPublisher(BasePublisher):
    """
    POST a JSON payload to an arbitrary webhook URL.

    Compatible with n8n, Make, Zapier, and custom automations.
    """

    name = "webhook"

    def __init__(
        self,
        enabled: bool = False,
        timeout: int = 30,
        url: str = "",
        headers: dict[str, str] | None = None,
        **settings: Any,
    ) -> None:
        super().__init__(enabled=enabled, timeout=timeout, **settings)
        self.url = str(url or "").strip()
        self.headers = dict(headers or {})
        self.headers.setdefault("Content-Type", "application/json")

    def is_ready(self) -> bool:
        return bool(self.enabled and self.url)

    def publish(self, payload: PublishPayload) -> PublicationResult:
        started = time.perf_counter()
        if not self.is_ready():
            return PublicationResult(
                status="failed",
                platform=self.name,
                duration=time.perf_counter() - started,
                error="webhook publisher is not ready",
            )

        body = {
            "event": "publication.ready",
            "title": payload.title,
            "text": payload.text,
            "summary": payload.summary,
            "url": payload.url,
            "source": payload.source,
            "image": payload.image,
            "tags": list(payload.tags),
            "metadata": dict(payload.metadata),
        }
        try:
            response = requests.post(
                self.url,
                json=body,
                headers=self.headers,
                timeout=self.timeout,
            )
        except requests.RequestException as exc:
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
        return PublicationResult(
            status="published",
            platform=self.name,
            url=self.url,
            published_at=PublicationResult.now_iso(),
            duration=duration,
        )
