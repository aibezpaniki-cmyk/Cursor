"""Telegram platform publisher — wraps existing TelegramPublisher."""

from __future__ import annotations

import time
from typing import Any

from taipu.clients.telegram_client import SendResult, TelegramPublisher
from taipu.errors import PublishError, RateLimitError
from taipu.publishers.base_publisher import BasePublisher, PublicationResult, PublishPayload


class TelegramPlatformPublisher(BasePublisher):
    """
    Multi-platform adapter over ``taipu.clients.telegram_client.TelegramPublisher``.

    Does not replace or rewrite the original class. When the queue has already
    split text into parts, ``metadata["preformatted"]`` is set and ``text`` is
    sent as-is (with optional ``reply_to_message_id``).
    """

    name = "telegram"

    def __init__(
        self,
        enabled: bool = True,
        timeout: int = 30,
        bot_token: str = "",
        channel_id: str = "",
        client: TelegramPublisher | None = None,
        **settings: Any,
    ) -> None:
        super().__init__(enabled=enabled, timeout=timeout, **settings)
        self.bot_token = str(bot_token or "").strip()
        self.channel_id = str(channel_id or "").strip()
        self._client = client
        if self._client is None and self.bot_token and self.channel_id:
            self._client = TelegramPublisher(
                bot_token=self.bot_token,
                channel_id=self.channel_id,
                timeout=self.timeout,
            )

    def is_ready(self) -> bool:
        return self.enabled and self._client is not None

    def publish(self, payload: PublishPayload) -> PublicationResult:
        started = time.perf_counter()
        if not self.is_ready() or self._client is None:
            return PublicationResult(
                status="failed",
                platform=self.name,
                duration=time.perf_counter() - started,
                error="telegram publisher is not ready",
                retryable=False,
            )

        message, reply_to = _resolve_message(payload)
        try:
            result: SendResult = self._client.send_message(
                message,
                reply_to_message_id=reply_to,
            )
        except PublishError as exc:
            duration = time.perf_counter() - started
            retry_after = (
                float(exc.retry_after)
                if isinstance(exc, RateLimitError) and exc.retry_after is not None
                else None
            )
            return PublicationResult(
                status="failed",
                platform=self.name,
                duration=duration,
                error=str(exc),
                retryable=bool(exc.retryable),
                retry_after=retry_after,
                uncertain=bool(getattr(exc, "uncertain", False)),
            )

        duration = time.perf_counter() - started
        return PublicationResult(
            status="published",
            platform=self.name,
            url=f"telegram:{self.channel_id}:{result.message_id}",
            published_at=PublicationResult.now_iso(),
            duration=duration,
            message_id=result.message_id,
            chat_id=result.chat_id,
        )


# Keep a module-level alias matching the requested filename convention.
TelegramPublisherAdapter = TelegramPlatformPublisher


def _resolve_message(payload: PublishPayload) -> tuple[str, int | None]:
    meta = dict(payload.metadata or {})
    reply_raw = meta.get("reply_to_message_id")
    reply_to: int | None = None
    if reply_raw is not None and str(reply_raw).strip() != "":
        reply_to = int(reply_raw)

    if meta.get("preformatted"):
        return str(payload.text or ""), reply_to
    return _format_message(payload), reply_to


def format_telegram_payload(payload: PublishPayload) -> str:
    """Build the Telegram channel message body from a publish payload."""
    parts = [f"📰 {payload.title}", ""]
    body = (payload.text or payload.summary or "").strip()
    if body:
        parts.append(body)
        parts.append("")
    parts.append(payload.url or "")
    return "\n".join(parts).rstrip() + "\n"


def _format_message(payload: PublishPayload) -> str:
    return format_telegram_payload(payload)
