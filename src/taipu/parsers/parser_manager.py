"""ParserManager — Firecrawl → ScrapeCreators → HTML fallback chain."""

from __future__ import annotations

import time
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from taipu.logger import get_logger
from taipu.parsers.base_parser import BaseParser, ParsedArticle, ParserError
from taipu.parsers.cache import ParserCache
from taipu.parsers.firecrawl_parser import FirecrawlParser
from taipu.parsers.html_parser import HtmlParser
from taipu.parsers.scrapecreators_parser import ScrapeCreatorsParser
from taipu.paths import resolve_project_root


class ParserManager:
    """
    Try parsers in order until one returns a ``ParsedArticle``.

    Fallback chain:
    1. Firecrawl
    2. ScrapeCreators
    3. HTML Parser
    4. raise ``ParserError``
    """

    def __init__(
        self,
        firecrawl: dict[str, Any] | None = None,
        scrapecreators: dict[str, Any] | None = None,
        html: dict[str, Any] | None = None,
        cache_dir: str | Path | None = None,
        cache_ttl_seconds: int = 86400,
        parsers: Iterable[BaseParser] | None = None,
    ) -> None:
        self.logger = get_logger()
        resolved_cache = Path(cache_dir) if cache_dir else resolve_project_root() / "cache"
        self.cache = ParserCache(resolved_cache, ttl_seconds=cache_ttl_seconds)
        self.last_parser: str = ""
        self.last_duration: float = 0.0
        self.last_size: int = 0
        self.last_from_cache: bool = False

        if parsers is not None:
            self.parsers: list[BaseParser] = list(parsers)
        else:
            self.parsers = [
                FirecrawlParser(**_settings(firecrawl)),
                ScrapeCreatorsParser(**_settings(scrapecreators)),
                HtmlParser(**_settings(html)),
            ]

        for parser in self.parsers:
            self.logger.info(
                "ParserManager: registered %s enabled=%s ready=%s",
                parser.name,
                parser.enabled,
                parser.is_ready(),
            )

    def parse(self, url: str) -> ParsedArticle:
        """
        Parse ``url`` using cache + fallback chain.

        Callers (e.g. ``ResearchManager``) should not inspect which parser
        succeeded — only the returned ``ParsedArticle``.
        """
        target = (url or "").strip()
        if not target:
            raise ParserError("ParserManager: empty url")

        started = time.perf_counter()
        cached = self.cache.get(target)
        if cached is not None:
            self.last_parser = str(cached.metadata.get("parser", "cache") or "cache")
            self.last_duration = time.perf_counter() - started
            self.last_size = cached.size
            self.last_from_cache = True
            self.logger.info(
                "ParserManager: cache hit parser=%s duration=%.3fs size=%s url=%s",
                self.last_parser,
                self.last_duration,
                self.last_size,
                target,
            )
            return cached

        errors: list[str] = []
        for parser in self.parsers:
            if not parser.is_ready():
                self.logger.info(
                    "ParserManager: skip %s (not ready)",
                    parser.name,
                )
                continue

            attempt_started = time.perf_counter()
            try:
                article = parser.parse(target)
            except ParserError as exc:
                duration = time.perf_counter() - attempt_started
                errors.append(f"{parser.name}: {exc}")
                self.logger.warning(
                    "ParserManager: %s failed in %.3fs (%s)",
                    parser.name,
                    duration,
                    exc,
                )
                continue
            except Exception as exc:  # noqa: BLE001 — try next parser
                duration = time.perf_counter() - attempt_started
                errors.append(f"{parser.name}: {exc}")
                self.logger.exception(
                    "ParserManager: %s unexpected error in %.3fs",
                    parser.name,
                    duration,
                )
                continue

            duration = time.perf_counter() - attempt_started
            meta = dict(article.metadata or {})
            meta["parser"] = parser.name
            meta["parse_duration"] = duration
            article.metadata = meta

            self.cache.set(target, article, parser_name=parser.name)
            self.last_parser = parser.name
            self.last_duration = time.perf_counter() - started
            self.last_size = article.size
            self.last_from_cache = False
            self.logger.info(
                "ParserManager: success parser=%s duration=%.3fs size=%s url=%s",
                parser.name,
                self.last_duration,
                self.last_size,
                target,
            )
            return article

        self.last_parser = ""
        self.last_duration = time.perf_counter() - started
        self.last_size = 0
        self.last_from_cache = False
        detail = "; ".join(errors) if errors else "no parsers available"
        self.logger.error(
            "ParserManager: all parsers failed duration=%.3fs url=%s (%s)",
            self.last_duration,
            target,
            detail,
        )
        raise ParserError(f"All parsers failed for {target}: {detail}")


def _settings(raw: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(raw, dict):
        return {"enabled": True, "timeout": 30}
    return {
        "enabled": bool(raw.get("enabled", True)),
        "timeout": int(raw.get("timeout", 30) or 30),
        "api_key": str(raw.get("api_key", "") or ""),
        "base_url": str(raw.get("base_url", "") or ""),
    }
