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
        "ai_provider": "auto",
        "enable_rewrite": True,
        "enable_title": True,
        "enable_summary": True,
        "enable_publish": True,
        "enable_content_studio": True,
        "minimum_quality_score": 70,
        "duplicate_threshold": 0.9,
        "in_flight_ttl_minutes": 30,
        "max_items_per_run": 10,
        "max_input_chars": 8000,
        "max_llm_calls_per_run": 20,
        "rss_timeout": 30,
        "rss_max_workers": 5,
        "telegram_min_interval_seconds": 3.0,
        "rewrite_cache_ttl_hours": 168,
        "loop_interval_seconds": 300.0,
        "publish_max_total_attempts": 10,
    }
    ALLOWED_AI_MODES = {
        "auto",
        "mock",
        "openrouter",
        "hydra",
        "huggingface",
    }

    def __init__(
        self,
        path: str | Path,
        *,
        allow_placeholders: bool = False,
    ) -> None:
        self.path = Path(path)
        self.allow_placeholders = allow_placeholders
        self._data = self._load()
        self._validate()

        self.bot_token: str = str(self._data["BOT_TOKEN"]).strip()
        self.channel_id: str = str(self._data["CHANNEL_ID"]).strip()
        self.timezone: str = str(self._data.get("TIMEZONE", self.DEFAULTS["TIMEZONE"])).strip()
        self.log_level: str = (
            str(self._data.get("LOG_LEVEL", self.DEFAULTS["LOG_LEVEL"])).strip().upper()
        )
        self.rss_feeds: list[str] = self._parse_rss_feeds(self._data.get("RSS_FEEDS", []))
        self.ai_provider: str = str(
            self._data.get("ai_provider", self.DEFAULTS["ai_provider"])
        ).strip().lower() or str(self.DEFAULTS["ai_provider"])
        self.ai_providers: dict[str, Any] = self._parse_ai_providers(
            self._data.get("AI_PROVIDERS", {})
        )
        self.enable_rewrite: bool = self._as_bool(
            self._data.get("enable_rewrite", self.DEFAULTS["enable_rewrite"])
        )
        self.enable_title: bool = self._as_bool(
            self._data.get("enable_title", self.DEFAULTS["enable_title"])
        )
        self.enable_summary: bool = self._as_bool(
            self._data.get("enable_summary", self.DEFAULTS["enable_summary"])
        )
        self.enable_publish: bool = self._as_bool(
            self._data.get("enable_publish", self.DEFAULTS["enable_publish"])
        )
        self.enable_content_studio: bool = self._as_bool(
            self._data.get(
                "enable_content_studio",
                self.DEFAULTS["enable_content_studio"],
            )
        )
        self.content_studio: dict[str, Any] = self._parse_content_studio(
            self._data.get("CONTENT_STUDIO", {})
        )
        self.minimum_quality_score: int = int(
            self._data.get(
                "minimum_quality_score",
                self.DEFAULTS["minimum_quality_score"],
            )
        )
        self.duplicate_threshold: float = float(
            self._data.get(
                "duplicate_threshold",
                self.DEFAULTS["duplicate_threshold"],
            )
        )
        self.in_flight_ttl_minutes: int = int(
            str(
                self._data.get(
                    "in_flight_ttl_minutes",
                    self.DEFAULTS["in_flight_ttl_minutes"],
                )
                or self.DEFAULTS["in_flight_ttl_minutes"]
            )
        )
        if self.in_flight_ttl_minutes <= 0:
            self.in_flight_ttl_minutes = int(str(self.DEFAULTS["in_flight_ttl_minutes"]))
        self.max_items_per_run: int = int(
            str(
                self._data.get("max_items_per_run", self.DEFAULTS["max_items_per_run"])
                or self.DEFAULTS["max_items_per_run"]
            )
        )
        if self.max_items_per_run < 0:
            self.max_items_per_run = int(str(self.DEFAULTS["max_items_per_run"]))
        self.max_input_chars: int = int(
            str(
                self._data.get("max_input_chars", self.DEFAULTS["max_input_chars"])
                or self.DEFAULTS["max_input_chars"]
            )
        )
        if self.max_input_chars <= 0:
            self.max_input_chars = int(str(self.DEFAULTS["max_input_chars"]))
        self.max_llm_calls_per_run: int = int(
            str(
                self._data.get(
                    "max_llm_calls_per_run",
                    self.DEFAULTS["max_llm_calls_per_run"],
                )
                or self.DEFAULTS["max_llm_calls_per_run"]
            )
        )
        if self.max_llm_calls_per_run < 0:
            self.max_llm_calls_per_run = int(str(self.DEFAULTS["max_llm_calls_per_run"]))
        self.rss_timeout: float = float(
            str(
                self._data.get("rss_timeout", self.DEFAULTS["rss_timeout"])
                or self.DEFAULTS["rss_timeout"]
            )
        )
        self.rss_max_workers: int = int(
            str(
                self._data.get("rss_max_workers", self.DEFAULTS["rss_max_workers"])
                or self.DEFAULTS["rss_max_workers"]
            )
        )
        if self.rss_max_workers <= 0:
            self.rss_max_workers = int(str(self.DEFAULTS["rss_max_workers"]))
        self.telegram_min_interval_seconds: float = float(
            str(
                self._data.get(
                    "telegram_min_interval_seconds",
                    self.DEFAULTS["telegram_min_interval_seconds"],
                )
                or self.DEFAULTS["telegram_min_interval_seconds"]
            )
        )
        if self.telegram_min_interval_seconds < 0:
            self.telegram_min_interval_seconds = float(
                str(self.DEFAULTS["telegram_min_interval_seconds"])
            )
        self.rewrite_cache_ttl_hours: float = float(
            str(
                self._data.get(
                    "rewrite_cache_ttl_hours",
                    self.DEFAULTS["rewrite_cache_ttl_hours"],
                )
                or self.DEFAULTS["rewrite_cache_ttl_hours"]
            )
        )
        if self.rewrite_cache_ttl_hours < 0:
            self.rewrite_cache_ttl_hours = float(str(self.DEFAULTS["rewrite_cache_ttl_hours"]))
        self.forbidden_words: list[str] = self._parse_string_list(
            self._data.get("forbidden_words", [])
        )
        self.firecrawl: dict[str, Any] = self._parse_parser_section(
            self._data.get("FIRECRAWL", {}),
            default_timeout=60,
        )
        self.scrapecreators: dict[str, Any] = self._parse_parser_section(
            self._data.get("SCRAPECREATORS", {}),
            default_timeout=45,
        )
        self.html_parser: dict[str, Any] = self._parse_parser_section(
            self._data.get("HTML", {}),
            default_timeout=30,
            require_api_key=False,
        )
        self.publishers: dict[str, Any] = self._parse_publishers(self._data.get("PUBLISHERS", {}))
        self.publish_max_attempts: int = int(self._data.get("publish_max_attempts", 3) or 3)
        self.publish_retry_base_delay: float = float(
            self._data.get("publish_retry_base_delay", 30) or 30
        )
        self.publish_max_total_attempts: int = max(
            1,
            int(
                self._data.get(
                    "publish_max_total_attempts",
                    self.DEFAULTS["publish_max_total_attempts"],
                )
                or int(str(self.DEFAULTS["publish_max_total_attempts"]))
            ),
        )
        self.loop_interval_seconds: float = max(
            0.0,
            float(
                self._data.get(
                    "loop_interval_seconds",
                    self.DEFAULTS["loop_interval_seconds"],
                )
                or float(str(self.DEFAULTS["loop_interval_seconds"]))
            ),
        )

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
                f"Unable to read config file: {self.path}\n" f"System error: {exc}"
            ) from exc

        if not isinstance(data, dict):
            raise ConfigError(
                f"Config root must be a JSON object (got {type(data).__name__}): " f"{self.path}"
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
        if (
            not self.allow_placeholders
            and str(self._data["BOT_TOKEN"]).strip() == placeholder_token
        ):
            raise ConfigError(
                "BOT_TOKEN still contains the example placeholder.\n"
                "Replace it with a real token from @BotFather."
            )

        log_level = str(self._data.get("LOG_LEVEL", self.DEFAULTS["LOG_LEVEL"])).strip().upper()
        allowed_levels = {"CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG", "NOTSET"}
        if log_level not in allowed_levels:
            allowed = ", ".join(sorted(allowed_levels))
            raise ConfigError(f"Invalid LOG_LEVEL: {log_level!r}\n" f"Allowed values: {allowed}")

        if "RSS_FEEDS" in self._data and not isinstance(self._data["RSS_FEEDS"], list):
            raise ConfigError("RSS_FEEDS must be a JSON array of feed URLs.\n" f"File: {self.path}")

        ai_provider = (
            str(self._data.get("ai_provider", self.DEFAULTS["ai_provider"])).strip().lower()
            or self.DEFAULTS["ai_provider"]
        )
        if ai_provider not in self.ALLOWED_AI_MODES:
            allowed = ", ".join(sorted(self.ALLOWED_AI_MODES))
            raise ConfigError(
                f"Invalid ai_provider: {ai_provider!r}\n" f"Allowed values: {allowed}"
            )

        if "AI_PROVIDERS" in self._data and not isinstance(self._data["AI_PROVIDERS"], dict):
            raise ConfigError(
                "AI_PROVIDERS must be a JSON object of provider settings.\n" f"File: {self.path}"
            )

        for section in ("FIRECRAWL", "SCRAPECREATORS", "HTML"):
            if section in self._data and not isinstance(self._data[section], dict):
                raise ConfigError(
                    f"{section} must be a JSON object with enabled/timeout/api_key.\n"
                    f"File: {self.path}"
                )

        if "PUBLISHERS" in self._data and not isinstance(self._data["PUBLISHERS"], dict):
            raise ConfigError(
                "PUBLISHERS must be a JSON object of platform settings.\n" f"File: {self.path}"
            )

        if "CONTENT_STUDIO" in self._data and not isinstance(self._data["CONTENT_STUDIO"], dict):
            raise ConfigError("CONTENT_STUDIO must be a JSON object.\n" f"File: {self.path}")

    @staticmethod
    def _as_bool(value: Any) -> bool:
        if isinstance(value, bool):
            return value
        if isinstance(value, int | float):
            return bool(value)
        text = str(value or "").strip().lower()
        if text in {"1", "true", "yes", "on"}:
            return True
        if text in {"0", "false", "no", "off", ""}:
            return False
        return bool(value)

    @staticmethod
    def _parse_string_list(raw: Any) -> list[str]:
        if raw is None:
            return []
        if not isinstance(raw, list):
            return []
        values: list[str] = []
        for item in raw:
            text = str(item).strip()
            if text:
                values.append(text)
        return values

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

    @staticmethod
    def _parse_ai_providers(raw: Any) -> dict[str, Any]:
        if not isinstance(raw, dict):
            return {}
        parsed: dict[str, Any] = {}
        for name, settings in raw.items():
            key = str(name).strip().lower()
            if not key:
                continue
            if isinstance(settings, dict):
                parsed[key] = dict(settings)
            else:
                parsed[key] = {}
        return parsed

    @classmethod
    def _parse_parser_section(
        cls,
        raw: Any,
        default_timeout: int = 30,
        require_api_key: bool = True,
    ) -> dict[str, Any]:
        data = raw if isinstance(raw, dict) else {}
        enabled = cls._as_bool(data.get("enabled", True))
        timeout_raw = data.get("timeout", default_timeout)
        try:
            timeout = int(timeout_raw)
        except (TypeError, ValueError):
            timeout = default_timeout
        if timeout <= 0:
            timeout = default_timeout
        api_key = str(data.get("api_key", "") or "").strip()
        base_url = str(data.get("base_url", "") or "").strip()
        result: dict[str, Any] = {
            "enabled": enabled,
            "timeout": timeout,
            "api_key": api_key,
        }
        if base_url:
            result["base_url"] = base_url
        if not require_api_key:
            result.setdefault("api_key", "")
        return result

    @classmethod
    def _parse_content_studio(cls, raw: Any) -> dict[str, Any]:
        data = raw if isinstance(raw, dict) else {}
        frequency = str(data.get("calendar_frequency", "standard") or "standard").strip()
        if frequency not in {"light", "standard", "dense"}:
            frequency = "standard"
        platforms_raw = data.get("platforms")
        platforms: list[str] = []
        if isinstance(platforms_raw, list):
            platforms = [str(item).strip().lower() for item in platforms_raw if str(item).strip()]
        return {
            "enabled": cls._as_bool(data.get("enabled", True)),
            "calendar_frequency": frequency,
            "platforms": platforms,
        }

    @classmethod
    def _parse_publishers(cls, raw: Any) -> dict[str, Any]:
        if not isinstance(raw, dict):
            return {}
        parsed: dict[str, Any] = {}
        for name, settings in raw.items():
            key = str(name).strip().lower()
            if not key:
                continue
            if isinstance(settings, dict):
                item = dict(settings)
                if "enabled" in item:
                    item["enabled"] = cls._as_bool(item.get("enabled"))
                parsed[key] = item
            else:
                parsed[key] = {"enabled": False}
        return parsed

    @staticmethod
    def _mask_secret(value: str) -> str:
        """
        Mask a secret for logs: keep only a short prefix, never the suffix.

        Example: ``abcd…`` (ellipsis, no trailing characters from the token).
        """
        text = str(value or "")
        if not text:
            return ""
        if len(text) <= 4:
            return "***"
        return f"{text[:4]}…"

    def as_dict(self) -> dict[str, Any]:
        """Return a safe copy of settings (secrets masked)."""
        masked = self._mask_secret(self.bot_token)
        providers: dict[str, Any] = {}
        for name, settings in self.ai_providers.items():
            safe = dict(settings)
            api_key = str(safe.get("api_key", "") or "")
            if api_key:
                safe["api_key"] = self._mask_secret(api_key)
            providers[name] = safe

        def mask_parser(section: dict[str, Any]) -> dict[str, Any]:
            safe = dict(section)
            if safe.get("api_key"):
                safe["api_key"] = self._mask_secret(str(safe["api_key"]))
            return safe

        def mask_publisher(section: dict[str, Any]) -> dict[str, Any]:
            safe = dict(section)
            for key in (
                "api_key",
                "api_token",
                "access_token",
                "app_password",
                "password",
                "bot_token",
            ):
                if safe.get(key):
                    safe[key] = self._mask_secret(str(safe[key]))
            return safe

        publishers = {name: mask_publisher(settings) for name, settings in self.publishers.items()}

        return {
            "BOT_TOKEN": masked,
            "CHANNEL_ID": self.channel_id,
            "TIMEZONE": self.timezone,
            "LOG_LEVEL": self.log_level,
            "ai_provider": self.ai_provider,
            "enable_rewrite": self.enable_rewrite,
            "enable_title": self.enable_title,
            "enable_summary": self.enable_summary,
            "enable_publish": self.enable_publish,
            "enable_content_studio": self.enable_content_studio,
            "CONTENT_STUDIO": dict(self.content_studio),
            "minimum_quality_score": self.minimum_quality_score,
            "duplicate_threshold": self.duplicate_threshold,
            "in_flight_ttl_minutes": self.in_flight_ttl_minutes,
            "max_items_per_run": self.max_items_per_run,
            "max_input_chars": self.max_input_chars,
            "max_llm_calls_per_run": self.max_llm_calls_per_run,
            "rss_timeout": self.rss_timeout,
            "rss_max_workers": self.rss_max_workers,
            "telegram_min_interval_seconds": self.telegram_min_interval_seconds,
            "rewrite_cache_ttl_hours": self.rewrite_cache_ttl_hours,
            "forbidden_words": list(self.forbidden_words),
            "AI_PROVIDERS": providers,
            "FIRECRAWL": mask_parser(self.firecrawl),
            "SCRAPECREATORS": mask_parser(self.scrapecreators),
            "HTML": mask_parser(self.html_parser),
            "PUBLISHERS": publishers,
            "publish_max_attempts": self.publish_max_attempts,
            "publish_retry_base_delay": self.publish_retry_base_delay,
            "publish_max_total_attempts": self.publish_max_total_attempts,
            "loop_interval_seconds": self.loop_interval_seconds,
            "RSS_FEEDS": list(self.rss_feeds),
        }
