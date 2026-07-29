"""Telegram Bot API client with limits, throttling, and typed errors."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, NoReturn

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from taipu.errors import (
    AuthError,
    PublishError,
    RateLimitError,
    SendUncertainError,
    TransientError,
)

logger = logging.getLogger(__name__)

TELEGRAM_TEXT_LIMIT = 4096
TELEGRAM_CAPTION_LIMIT = 1024
DEFAULT_MIN_INTERVAL_SECONDS = 3.0
_PART_RATE_LIMIT_RETRIES = 2


def _connection_aborted_after_send(exc: BaseException) -> bool:
    """True when the TCP session likely dropped after request bytes were sent."""
    try:
        from urllib3.exceptions import ProtocolError as Urllib3ProtocolError
    except ImportError:  # pragma: no cover
        Urllib3ProtocolError = None  # type: ignore[misc, assignment]

    causes: list[BaseException] = [exc]
    current: BaseException | None = exc
    seen: set[int] = set()
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        cause = current.__cause__ or current.__context__
        if isinstance(cause, BaseException):
            causes.append(cause)
            current = cause
        else:
            args = getattr(current, "args", ())
            nested = args[0] if args else None
            if isinstance(nested, BaseException):
                causes.append(nested)
                current = nested
            else:
                break

    for item in causes:
        if Urllib3ProtocolError is not None and isinstance(item, Urllib3ProtocolError):
            return True
        name = type(item).__name__
        if name in {"ProtocolError", "RemoteDisconnected", "IncompleteRead"}:
            return True
        text = str(item).lower()
        if any(
            needle in text
            for needle in (
                "connection aborted",
                "remote end closed",
                "broken pipe",
                "connection reset",
            )
        ):
            return True
    return False

# HTTPAdapter retries apply to safe/idempotent GET only.
# POST (sendMessage / sendPhoto) must never be auto-retried: Telegram may have
# already accepted the message. Queue-level claim + RetryManager is the only
# send retry layer (publish_max_attempts, default 3).
_GET_RETRY = Retry(
    total=3,
    connect=3,
    read=3,
    status=3,
    backoff_factor=0.5,
    status_forcelist=(500, 502, 503, 504),
    allowed_methods=frozenset({"GET"}),
    raise_on_status=False,
)


@dataclass(frozen=True)
class SendResult:
    """Successful send result for a single Bot API message."""

    message_id: int
    chat_id: str
    parts: int = 1

    def __bool__(self) -> bool:
        return True


def split_telegram_text(text: str, limit: int = TELEGRAM_TEXT_LIMIT) -> list[str]:
    """Split text into chunks no longer than ``limit`` (paragraphs / words).

    Callers (``PublisherManager`` / ``PublishStage``) must split before
    enqueueing; ``TelegramPublisher.send_message`` rejects text longer than
    the Bot API limit.
    """
    if len(text) <= limit:
        return [text] if text else [""]

    parts: list[str] = []
    remaining = text
    while remaining:
        if len(remaining) <= limit:
            parts.append(remaining)
            break
        chunk = remaining[:limit]
        split_at = max(chunk.rfind("\n\n"), chunk.rfind("\n"), chunk.rfind(" "))
        if split_at < limit // 4:
            split_at = limit
        parts.append(remaining[:split_at].rstrip())
        remaining = remaining[split_at:].lstrip()
    return parts


class TelegramPublisher:
    """
    Publish text and photos to a Telegram channel using Bot API.

    Uses ``requests.Session`` with GET-only HTTPAdapter retries and a
    configurable inter-message throttle (default 3s ≈ 20 msg/min per channel).

    Long text must be split by the caller into separate queue items; this
    client sends one message per call. Caption text longer than 1024 must also
    be enqueued as a follow-up message (not sent via an internal ``send_message``).

    Send retries: only the publication queue (``publish_max_attempts``, default
    3). Adapter never retries POST. Mid-send 429 is handled inside
    ``_post_json_with_part_retry`` (sleep + retry the same payload up to 2 times).
    """

    API_BASE = "https://api.telegram.org"
    DEFAULT_TIMEOUT = 30.0

    def __init__(
        self,
        bot_token: str,
        channel_id: str,
        timeout: float | int = DEFAULT_TIMEOUT,
        *,
        min_interval_seconds: float = DEFAULT_MIN_INTERVAL_SECONDS,
    ) -> None:
        self.bot_token = bot_token.strip()
        self.channel_id = str(channel_id).strip()
        self.timeout = float(timeout)
        self.min_interval_seconds = max(0.0, float(min_interval_seconds))
        self.base_url = f"{self.API_BASE}/bot{self.bot_token}"
        self._session = self._build_session()
        self._last_send_at = 0.0
        self.last_result: SendResult | None = None

    @property
    def chat_id(self) -> str:
        return self.channel_id

    def _url(self, method: str) -> str:
        return f"{self.base_url}/{method}"

    @staticmethod
    def _build_session() -> requests.Session:
        session = requests.Session()
        adapter = HTTPAdapter(max_retries=_GET_RETRY)
        session.mount("https://", adapter)
        session.mount("http://", adapter)
        return session

    def _throttle(self) -> None:
        if self.min_interval_seconds <= 0:
            return
        elapsed = time.monotonic() - self._last_send_at
        if elapsed < self.min_interval_seconds:
            time.sleep(self.min_interval_seconds - elapsed)

    def _mark_sent(self) -> None:
        self._last_send_at = time.monotonic()

    def _raise_post_transport(self, exc: BaseException) -> NoReturn:
        """Map POST transport failures by whether bytes may have reached Telegram."""
        if isinstance(exc, requests.ConnectTimeout):
            raise TransientError(f"Telegram POST connect timeout: {exc}") from exc
        if isinstance(exc, requests.ReadTimeout):
            raise SendUncertainError(
                f"Telegram POST read timeout (possible duplicate): {exc}"
            ) from exc
        if isinstance(exc, requests.Timeout):
            raise SendUncertainError(
                f"Telegram POST timeout (possible duplicate): {exc}"
            ) from exc
        if isinstance(exc, requests.exceptions.ChunkedEncodingError):
            raise SendUncertainError(
                f"Telegram POST aborted mid-response (possible duplicate): {exc}"
            ) from exc
        if isinstance(exc, requests.ConnectionError):
            if _connection_aborted_after_send(exc):
                raise SendUncertainError(
                    f"Telegram POST connection aborted (possible duplicate): {exc}"
                ) from exc
            raise TransientError(f"Telegram POST connection error: {exc}") from exc
        raise TransientError(f"Telegram network error: {exc}") from exc

    def _post_json(self, method: str, payload: dict[str, Any]) -> dict[str, Any]:
        url = f"{self.base_url}/{method}"
        self._throttle()
        response: requests.Response
        try:
            response = self._session.post(url, json=payload, timeout=self.timeout)
        except requests.ConnectTimeout as exc:
            self._raise_post_transport(exc)
        except requests.ReadTimeout as exc:
            self._raise_post_transport(exc)
        except requests.Timeout as exc:
            self._raise_post_transport(exc)
        except requests.exceptions.ChunkedEncodingError as exc:
            self._raise_post_transport(exc)
        except requests.ConnectionError as exc:
            self._raise_post_transport(exc)
        except requests.RequestException as exc:
            self._raise_post_transport(exc)
        finally:
            self._mark_sent()
        return self._parse_response(response)

    def _post_multipart(
        self,
        method: str,
        data: dict[str, str],
        files: dict[str, Any],
    ) -> dict[str, Any]:
        url = f"{self.base_url}/{method}"
        self._throttle()
        response: requests.Response
        try:
            response = self._session.post(url, data=data, files=files, timeout=self.timeout)
        except requests.ConnectTimeout as exc:
            self._raise_post_transport(exc)
        except requests.ReadTimeout as exc:
            self._raise_post_transport(exc)
        except requests.Timeout as exc:
            self._raise_post_transport(exc)
        except requests.exceptions.ChunkedEncodingError as exc:
            self._raise_post_transport(exc)
        except requests.ConnectionError as exc:
            self._raise_post_transport(exc)
        except requests.RequestException as exc:
            self._raise_post_transport(exc)
        finally:
            self._mark_sent()
        return self._parse_response(response)

    def _get(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        url = f"{self.base_url}/{method}"
        try:
            response = self._session.get(url, params=params, timeout=self.timeout)
        except requests.Timeout as exc:
            raise TransientError(f"Telegram timeout: {exc}") from exc
        except requests.RequestException as exc:
            raise TransientError(f"Telegram network error: {exc}") from exc
        return self._parse_response(response)

    def _parse_response(self, response: requests.Response) -> dict[str, Any]:
        # Auth failures before JSON body (or with empty/invalid body).
        if response.status_code in (401, 403):
            description = "Telegram unauthorized"
            try:
                body = response.json()
                if isinstance(body, dict):
                    description = str(body.get("description") or description)
            except (ValueError, TypeError, requests.JSONDecodeError):
                pass
            raise AuthError(description)

        if response.status_code == 429:
            retry_after = 1.0
            try:
                body = response.json()
                retry_after = float(body.get("parameters", {}).get("retry_after", 1))
            except (ValueError, TypeError, requests.JSONDecodeError):
                pass
            raise RateLimitError(
                f"Telegram rate limited, retry_after={retry_after}",
                retry_after=retry_after,
            )

        try:
            data = response.json()
        except ValueError as exc:
            raise TransientError(f"Telegram invalid JSON (HTTP {response.status_code})") from exc

        if response.status_code >= 500:
            raise TransientError(f"Telegram server error HTTP {response.status_code}")

        if not isinstance(data, dict):
            raise TransientError("Telegram response is not a JSON object")

        if not data.get("ok"):
            description = str(data.get("description", "unknown error"))
            error_code = data.get("error_code")
            if error_code == 429 or "retry after" in description.lower():
                params = data.get("parameters") or {}
                retry_after = float(params.get("retry_after", 1) or 1)
                raise RateLimitError(description, retry_after=retry_after)
            if error_code in (401, 403):
                raise AuthError(description)
            if 400 <= response.status_code < 500 or (
                isinstance(error_code, int) and 400 <= error_code < 500
            ):
                raise PublishError(description, retryable=False)
            raise TransientError(description)

        result = data.get("result")
        if not isinstance(result, dict):
            raise TransientError("Telegram response missing result object")
        return result

    def _post_json_with_part_retry(self, method: str, payload: dict[str, Any]) -> dict[str, Any]:
        """POST once; on 429 sleep(retry_after) and retry the same payload."""
        attempts = 0
        while True:
            try:
                return self._post_json(method, payload)
            except RateLimitError as exc:
                attempts += 1
                if attempts > _PART_RATE_LIMIT_RETRIES:
                    raise
                wait = float(exc.retry_after or 1.0)
                logger.warning(
                    "Telegram 429 on %s; sleeping %.1fs then retrying same part (%s/%s)",
                    method,
                    wait,
                    attempts,
                    _PART_RATE_LIMIT_RETRIES,
                )
                time.sleep(max(0.0, wait))

    def send_message(
        self,
        text: str,
        *,
        parse_mode: str | None = None,
        disable_web_page_preview: bool = True,
        reply_to_message_id: int | None = None,
    ) -> SendResult:
        """Send a single text message (max 4096 chars). Does not split."""
        if not text or not str(text).strip():
            raise PublishError("send_message failed: text is empty", retryable=False)

        body = str(text)
        if len(body) > TELEGRAM_TEXT_LIMIT:
            raise PublishError(
                f"send_message failed: text length {len(body)} exceeds "
                f"{TELEGRAM_TEXT_LIMIT}; split before enqueue",
                retryable=False,
            )

        payload: dict[str, Any] = {
            "chat_id": self.channel_id,
            "text": body,
            "disable_web_page_preview": disable_web_page_preview,
        }
        if parse_mode:
            payload["parse_mode"] = parse_mode
        if reply_to_message_id is not None:
            payload["reply_to_message_id"] = int(reply_to_message_id)

        result = self._post_json_with_part_retry("sendMessage", payload)
        if "message_id" not in result:
            raise PublishError(
                "send_message failed: Telegram response missing message_id",
                retryable=False,
            )
        message_id = int(result["message_id"])
        send_result = SendResult(message_id=message_id, chat_id=self.channel_id, parts=1)
        self.last_result = send_result
        logger.info("Telegram message sent id=%s", message_id)
        return send_result

    def send_photo(self, photo_path: str, caption: str = "") -> SendResult:
        """Send a local image; caption must fit 1024 (else enqueue separately)."""
        path = Path(photo_path)
        if not path.is_file():
            raise PublishError(
                f"send_photo failed: file not found: {path}",
                retryable=False,
            )

        caption_text = caption or ""
        if len(caption_text) > TELEGRAM_CAPTION_LIMIT:
            raise PublishError(
                f"send_photo failed: caption length {len(caption_text)} exceeds "
                f"{TELEGRAM_CAPTION_LIMIT}; enqueue caption as a separate message",
                retryable=False,
            )

        attempts = 0
        while True:
            try:
                with path.open("rb") as photo_file:
                    result = self._post_multipart(
                        "sendPhoto",
                        data={
                            "chat_id": self.channel_id,
                            "caption": caption_text,
                        },
                        files={"photo": (path.name, photo_file)},
                    )
                break
            except RateLimitError as exc:
                attempts += 1
                if attempts > _PART_RATE_LIMIT_RETRIES:
                    raise
                time.sleep(max(0.0, float(exc.retry_after or 1.0)))
            except OSError as exc:
                raise TransientError(f"send_photo failed: cannot read {path}: {exc}") from exc

        if "message_id" not in result:
            raise PublishError(
                "send_photo failed: Telegram response missing message_id",
                retryable=False,
            )
        photo_id = int(result["message_id"])
        send_result = SendResult(message_id=photo_id, chat_id=self.channel_id, parts=1)
        self.last_result = send_result
        logger.info("Telegram photo sent id=%s", photo_id)
        return send_result

    def send_photo_url(self, photo_url: str, caption: str = "") -> SendResult:
        """Send an image by URL; caption must fit 1024 (else enqueue separately)."""
        if not photo_url or not str(photo_url).strip():
            raise PublishError(
                "send_photo_url failed: photo_url is empty",
                retryable=False,
            )

        caption_text = caption or ""
        if len(caption_text) > TELEGRAM_CAPTION_LIMIT:
            raise PublishError(
                f"send_photo_url failed: caption length {len(caption_text)} exceeds "
                f"{TELEGRAM_CAPTION_LIMIT}; enqueue caption as a separate message",
                retryable=False,
            )

        result = self._post_json_with_part_retry(
            "sendPhoto",
            {
                "chat_id": self.channel_id,
                "photo": photo_url.strip(),
                "caption": caption_text,
            },
        )
        if "message_id" not in result:
            raise PublishError(
                "send_photo_url failed: Telegram response missing message_id",
                retryable=False,
            )
        message_id = int(result["message_id"])
        send_result = SendResult(message_id=message_id, chat_id=self.channel_id, parts=1)
        self.last_result = send_result
        logger.info("Telegram photo URL sent id=%s", message_id)
        return send_result

    def healthcheck(self) -> bool:
        """Verify bot token via getMe and that the channel is reachable."""
        try:
            self._get("getMe")
            self._get("getChat", params={"chat_id": self.channel_id})
        except PublishError as exc:
            logger.error("healthcheck failed: %s", exc)
            return False
        logger.info("Telegram healthcheck passed (channel=%s)", self.channel_id)
        return True

    def close(self) -> None:
        self._session.close()


# Alias for callers / docs that prefer the Client name.
TelegramClient = TelegramPublisher
