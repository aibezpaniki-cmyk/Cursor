"""WordPressPublisher — WordPress REST API."""

from __future__ import annotations

import time
from typing import Any
from urllib.parse import urljoin

import requests

from tap.publishers.base_publisher import BasePublisher, PublicationResult, PublishPayload


class WordPressPublisher(BasePublisher):
    """
    Create posts via ``POST /wp-json/wp/v2/posts``.

    Auth: Application Passwords (Basic auth username + app_password).
    """

    name = "wordpress"

    def __init__(
        self,
        enabled: bool = False,
        timeout: int = 30,
        base_url: str = "",
        username: str = "",
        app_password: str = "",
        status: str = "publish",
        **settings: Any,
    ) -> None:
        super().__init__(enabled=enabled, timeout=timeout, **settings)
        self.base_url = str(base_url or "").rstrip("/")
        self.username = str(username or "").strip()
        self.app_password = str(app_password or "").strip()
        self.post_status = str(status or "publish").strip() or "publish"

    def is_ready(self) -> bool:
        return bool(
            self.enabled and self.base_url and self.username and self.app_password
        )

    def publish(self, payload: PublishPayload) -> PublicationResult:
        started = time.perf_counter()
        if not self.is_ready():
            return PublicationResult(
                status="failed",
                platform=self.name,
                duration=time.perf_counter() - started,
                error="wordpress publisher is not ready",
            )

        endpoint = urljoin(self.base_url + "/", "wp-json/wp/v2/posts")
        content = payload.text or payload.summary or ""
        if payload.url:
            content = f"{content}\n\n<p>Source: <a href=\"{payload.url}\">{payload.url}</a></p>"
        body = {
            "title": payload.title or "Untitled",
            "content": content,
            "status": self.post_status,
            "excerpt": payload.summary or "",
        }
        try:
            response = requests.post(
                endpoint,
                json=body,
                auth=(self.username, self.app_password),
                timeout=self.timeout,
                headers={"Content-Type": "application/json"},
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
        try:
            data = response.json()
        except ValueError:
            data = {}
        link = ""
        if isinstance(data, dict):
            link = str(data.get("link") or data.get("guid", {}).get("rendered") or "")
        return PublicationResult(
            status="published",
            platform=self.name,
            url=link,
            published_at=PublicationResult.now_iso(),
            duration=duration,
        )
