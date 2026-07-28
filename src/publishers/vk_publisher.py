"""VKPublisher — VK API wall.post."""

from __future__ import annotations

import time
from typing import Any

import requests

from publishers.base_publisher import BasePublisher, PublicationResult, PublishPayload


class VKPublisher(BasePublisher):
    """
    Publish to a VK wall using ``wall.post``.

    Docs: https://dev.vk.com/method/wall.post
    """

    name = "vk"
    API_URL = "https://api.vk.com/method/wall.post"

    def __init__(
        self,
        enabled: bool = False,
        timeout: int = 30,
        access_token: str = "",
        owner_id: str = "",
        from_group: int = 1,
        api_version: str = "5.199",
        **settings: Any,
    ) -> None:
        super().__init__(enabled=enabled, timeout=timeout, **settings)
        self.access_token = str(access_token or "").strip()
        self.owner_id = str(owner_id or "").strip()
        self.from_group = int(from_group)
        self.api_version = str(api_version or "5.199")

    def is_ready(self) -> bool:
        return bool(self.enabled and self.access_token and self.owner_id)

    def publish(self, payload: PublishPayload) -> PublicationResult:
        started = time.perf_counter()
        if not self.is_ready():
            return PublicationResult(
                status="failed",
                platform=self.name,
                duration=time.perf_counter() - started,
                error="vk publisher is not ready",
            )

        message_parts = [payload.title]
        body = (payload.text or payload.summary or "").strip()
        if body:
            message_parts.append(body)
        if payload.url:
            message_parts.append(payload.url)
        message = "\n\n".join(part for part in message_parts if part)

        params = {
            "access_token": self.access_token,
            "owner_id": self.owner_id,
            "from_group": self.from_group,
            "message": message,
            "v": self.api_version,
        }
        try:
            response = requests.post(self.API_URL, data=params, timeout=self.timeout)
        except requests.RequestException as exc:
            return PublicationResult(
                status="failed",
                platform=self.name,
                duration=time.perf_counter() - started,
                error=str(exc),
            )

        duration = time.perf_counter() - started
        try:
            data = response.json()
        except ValueError:
            return PublicationResult(
                status="failed",
                platform=self.name,
                duration=duration,
                error=f"invalid JSON HTTP {response.status_code}",
            )

        if isinstance(data, dict) and data.get("error"):
            err = data["error"]
            message_err = ""
            if isinstance(err, dict):
                message_err = str(err.get("error_msg") or err)
            else:
                message_err = str(err)
            return PublicationResult(
                status="failed",
                platform=self.name,
                duration=duration,
                error=message_err,
            )

        post_id = ""
        if isinstance(data, dict):
            response_body = data.get("response")
            if isinstance(response_body, dict):
                post_id = str(response_body.get("post_id") or "")
            elif response_body is not None:
                post_id = str(response_body)
        result_url = ""
        if post_id:
            owner = self.owner_id.lstrip("-")
            prefix = "club" if str(self.owner_id).startswith("-") else "id"
            result_url = f"https://vk.com/{prefix}{owner}?w=wall{self.owner_id}_{post_id}"

        return PublicationResult(
            status="published",
            platform=self.name,
            url=result_url,
            published_at=PublicationResult.now_iso(),
            duration=duration,
        )
