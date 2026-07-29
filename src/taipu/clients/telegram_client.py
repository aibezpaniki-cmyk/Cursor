"""Telegram Bot API publisher (official HTTP API via requests)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import requests

from taipu.logger import get_logger


class TelegramPublisher:
    """Publish text and photos to a Telegram channel using Bot API."""

    API_BASE = "https://api.telegram.org"
    DEFAULT_TIMEOUT = 30

    def __init__(self, bot_token: str, channel_id: str, timeout: int = DEFAULT_TIMEOUT) -> None:
        self.bot_token = bot_token.strip()
        self.channel_id = str(channel_id).strip()
        self.timeout = timeout
        self.logger = get_logger()
        self._api_root = f"{self.API_BASE}/bot{self.bot_token}"

    def _url(self, method: str) -> str:
        return f"{self._api_root}/{method}"

    def _handle_response(self, response: requests.Response, action: str) -> bool:
        try:
            payload: dict[str, Any] = response.json()
        except ValueError:
            self.logger.error(
                "%s failed: invalid JSON response (HTTP %s): %s",
                action,
                response.status_code,
                response.text[:500],
            )
            return False

        if response.ok and payload.get("ok") is True:
            self.logger.info("%s succeeded", action)
            return True

        description = payload.get("description") or response.text[:500]
        error_code = payload.get("error_code", response.status_code)
        self.logger.error(
            "%s failed: error_code=%s description=%s",
            action,
            error_code,
            description,
        )
        return False

    def send_message(self, text: str) -> bool:
        """Send a plain text message to the configured channel."""
        if not text or not str(text).strip():
            self.logger.error("send_message failed: text is empty")
            return False

        try:
            response = requests.post(
                self._url("sendMessage"),
                json={
                    "chat_id": self.channel_id,
                    "text": text,
                    "disable_web_page_preview": True,
                },
                timeout=self.timeout,
            )
            return self._handle_response(response, "send_message")
        except requests.Timeout:
            self.logger.error("send_message failed: request timed out")
            return False
        except requests.RequestException as exc:
            self.logger.error("send_message failed: %s", exc)
            return False
        except Exception as exc:  # noqa: BLE001 — surface unexpected errors as False
            self.logger.exception("send_message failed unexpectedly: %s", exc)
            return False

    def send_photo(self, photo_path: str, caption: str = "") -> bool:
        """Send a local image file to the configured channel."""
        path = Path(photo_path)
        if not path.is_file():
            self.logger.error("send_photo failed: file not found: %s", path)
            return False

        try:
            with path.open("rb") as photo_file:
                response = requests.post(
                    self._url("sendPhoto"),
                    data={
                        "chat_id": self.channel_id,
                        "caption": caption or "",
                    },
                    files={"photo": (path.name, photo_file)},
                    timeout=self.timeout,
                )
            return self._handle_response(response, "send_photo")
        except requests.Timeout:
            self.logger.error("send_photo failed: request timed out")
            return False
        except requests.RequestException as exc:
            self.logger.error("send_photo failed: %s", exc)
            return False
        except OSError as exc:
            self.logger.error("send_photo failed: cannot read file %s (%s)", path, exc)
            return False
        except Exception as exc:  # noqa: BLE001
            self.logger.exception("send_photo failed unexpectedly: %s", exc)
            return False

    def send_photo_url(self, photo_url: str, caption: str = "") -> bool:
        """Send an image by public URL to the configured channel."""
        if not photo_url or not str(photo_url).strip():
            self.logger.error("send_photo_url failed: photo_url is empty")
            return False

        try:
            response = requests.post(
                self._url("sendPhoto"),
                json={
                    "chat_id": self.channel_id,
                    "photo": photo_url.strip(),
                    "caption": caption or "",
                },
                timeout=self.timeout,
            )
            return self._handle_response(response, "send_photo_url")
        except requests.Timeout:
            self.logger.error("send_photo_url failed: request timed out")
            return False
        except requests.RequestException as exc:
            self.logger.error("send_photo_url failed: %s", exc)
            return False
        except Exception as exc:  # noqa: BLE001
            self.logger.exception("send_photo_url failed unexpectedly: %s", exc)
            return False

    def healthcheck(self) -> bool:
        """Verify bot token via getMe and that the channel is reachable."""
        try:
            me_response = requests.get(self._url("getMe"), timeout=self.timeout)
            if not self._handle_response(me_response, "healthcheck.getMe"):
                return False

            chat_response = requests.get(
                self._url("getChat"),
                params={"chat_id": self.channel_id},
                timeout=self.timeout,
            )
            if not self._handle_response(chat_response, "healthcheck.getChat"):
                self.logger.error(
                    "Channel is unreachable. Make sure the bot is added to "
                    "%s as an administrator with permission to post messages.",
                    self.channel_id,
                )
                return False

            self.logger.info(
                "Telegram healthcheck passed (channel=%s)",
                self.channel_id,
            )
            return True
        except requests.Timeout:
            self.logger.error("healthcheck failed: request timed out")
            return False
        except requests.RequestException as exc:
            self.logger.error("healthcheck failed: %s", exc)
            return False
        except Exception as exc:  # noqa: BLE001
            self.logger.exception("healthcheck failed unexpectedly: %s", exc)
            return False
