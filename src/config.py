"""Application configuration loader."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


class ConfigError(Exception):
    """Raised when configuration is missing or invalid."""


class Config:
    """Load and validate project settings from a JSON file."""

    REQUIRED_KEYS = ("BOT_TOKEN", "CHANNEL_ID")
    DEFAULTS = {
        "TIMEZONE": "UTC",
        "LOG_LEVEL": "INFO",
        "ai_provider": "mock",
    }

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self._data = self._load()
        self._validate()

        self.bot_token: str = str(self._data["BOT_TOKEN"]).strip()
        self.channel_id: str = str(self._data["CHANNEL_ID"]).strip()
        self.timezone: str = str(
            self._data.get("TIMEZONE", self.DEFAULTS["TIMEZONE"])
        ).strip()
        self.log_level: str = str(
            self._data.get("LOG_LEVEL", self.DEFAULTS["LOG_LEVEL"])
        ).strip().upper()
        self.rss_feeds: list[str] = self._parse_rss_feeds(
            self._data.get("RSS_FEEDS", [])
        )
        self.ai_provider: str = str(
            self._data.get("ai_provider", self.DEFAULTS["ai_provider"])
        ).strip().lower() or self.DEFAULTS["ai_provider"]

    def _load(self) -> dict[str, Any]:
        if not self.path.exists():
            example = self.path.parent / "config.example.json"
            raise ConfigError(
                f"Config file not found: {self.path}\n"
                f"Copy the example and fill in your values:\n"
                f"  cp {example} {self.path}"
            )

        try:
            raw = self.path.read_text(encoding="utf-8")
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ConfigError(
                f"Config file contains invalid JSON: {self.path}\n"
                f"Parser error: {exc.msg} (line {exc.lineno}, column {exc.colno})"
            ) from exc
        except OSError as exc:
            raise ConfigError(
                f"Unable to read config file: {self.path}\n"
                f"System error: {exc}"
            ) from exc

        if not isinstance(data, dict):
            raise ConfigError(
                f"Config root must be a JSON object (got {type(data).__name__}): "
                f"{self.path}"
            )

        return data

    def _validate(self) -> None:
        missing = [
            key
            for key in self.REQUIRED_KEYS
            if key not in self._data or str(self._data.get(key, "")).strip() in ("", "null")
        ]
        if missing:
            keys = ", ".join(missing)
            raise ConfigError(
                f"Missing required config parameter(s): {keys}\n"
                f"File: {self.path}\n"
                f"See config/config.example.json for the expected format."
            )

        placeholder_token = "0000000000:XXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX"
        if str(self._data["BOT_TOKEN"]).strip() == placeholder_token:
            raise ConfigError(
                "BOT_TOKEN still contains the example placeholder.\n"
                "Replace it with a real token from @BotFather."
            )

        log_level = str(
            self._data.get("LOG_LEVEL", self.DEFAULTS["LOG_LEVEL"])
        ).strip().upper()
        allowed_levels = {"CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG", "NOTSET"}
        if log_level not in allowed_levels:
            allowed = ", ".join(sorted(allowed_levels))
            raise ConfigError(
                f"Invalid LOG_LEVEL: {log_level!r}\n"
                f"Allowed values: {allowed}"
            )

        if "RSS_FEEDS" in self._data and not isinstance(self._data["RSS_FEEDS"], list):
            raise ConfigError(
                "RSS_FEEDS must be a JSON array of feed URLs.\n"
                f"File: {self.path}"
            )

        ai_provider = str(
            self._data.get("ai_provider", self.DEFAULTS["ai_provider"])
        ).strip().lower() or self.DEFAULTS["ai_provider"]
        allowed_providers = {"mock", "huggingface", "openrouter", "gemini"}
        if ai_provider not in allowed_providers:
            allowed = ", ".join(sorted(allowed_providers))
            raise ConfigError(
                f"Invalid ai_provider: {ai_provider!r}\n"
                f"Allowed values: {allowed}"
            )

    @staticmethod
    def _parse_rss_feeds(raw: Any) -> list[str]:
        if raw is None:
            return []
        if not isinstance(raw, list):
            return []
        feeds: list[str] = []
        for item in raw:
            url = str(item).strip()
            if url:
                feeds.append(url)
        return feeds

    def as_dict(self) -> dict[str, Any]:
        """Return a safe copy of settings (token masked)."""
        token = self.bot_token
        masked = f"{token[:6]}…{token[-4:]}" if len(token) > 12 else "***"
        return {
            "BOT_TOKEN": masked,
            "CHANNEL_ID": self.channel_id,
            "TIMEZONE": self.timezone,
            "LOG_LEVEL": self.log_level,
            "ai_provider": self.ai_provider,
            "RSS_FEEDS": list(self.rss_feeds),
        }
