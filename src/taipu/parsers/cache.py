"""Disk cache for parsed articles (one URL → one cached result)."""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any

from taipu.logger import get_logger
from taipu.parsers.base_parser import ParsedArticle


class ParserCache:
    """Simple JSON file cache keyed by URL hash."""

    def __init__(
        self,
        cache_dir: str | Path,
        ttl_seconds: int = 86400,
    ) -> None:
        self.cache_dir = Path(cache_dir)
        self.ttl_seconds = int(ttl_seconds)
        self.logger = get_logger()
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _key(url: str) -> str:
        return hashlib.sha256(url.encode("utf-8")).hexdigest()

    def _path(self, url: str) -> Path:
        return self.cache_dir / f"{self._key(url)}.json"

    def get(self, url: str) -> ParsedArticle | None:
        """Return a cached article when present and not expired."""
        path = self._path(url)
        if not path.exists():
            return None
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            self.logger.warning("ParserCache: corrupt entry %s (%s)", path.name, exc)
            return None

        stored_at = float(payload.get("stored_at", 0) or 0)
        if self.ttl_seconds > 0 and stored_at > 0:
            age = time.time() - stored_at
            if age > self.ttl_seconds:
                self.logger.debug("ParserCache: expired %s", url)
                return None

        article_data = payload.get("article")
        if not isinstance(article_data, dict):
            return None
        article = ParsedArticle.from_dict(article_data)
        self.logger.info(
            "ParserCache: hit url=%s parser=%s size=%s",
            url,
            payload.get("parser", ""),
            article.size,
        )
        return article

    def set(
        self,
        url: str,
        article: ParsedArticle,
        parser_name: str = "",
        extra: dict[str, Any] | None = None,
    ) -> None:
        """Persist a parsed article for later reuse."""
        path = self._path(url)
        payload: dict[str, Any] = {
            "url": url,
            "parser": parser_name,
            "stored_at": time.time(),
            "article": article.to_dict(),
        }
        if extra:
            payload["extra"] = dict(extra)
        try:
            path.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            self.logger.debug("ParserCache: stored %s → %s", url, path.name)
        except OSError as exc:
            self.logger.warning("ParserCache: failed to store %s (%s)", url, exc)

    def clear(self) -> int:
        """Delete all cache files. Returns number of removed entries."""
        removed = 0
        for path in self.cache_dir.glob("*.json"):
            try:
                path.unlink()
                removed += 1
            except OSError:
                continue
        return removed
