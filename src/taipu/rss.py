"""RSS feed reader: requests + feedparser, ETag/Last-Modified, parallel fetch."""

from __future__ import annotations

import sqlite3
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import feedparser
import requests

from taipu.logger import get_logger

DEFAULT_USER_AGENT = "telegram-ai-publisher/0.1 (+https://github.com/aibezpaniki-cmyk/Cursor)"
DEFAULT_TIMEOUT = 30.0
DEFAULT_MAX_WORKERS = 5
DEFAULT_MAX_ITEMS = 10


@dataclass(slots=True)
class RSSEntry:
    """Normalized RSS/Atom item."""

    title: str
    url: str
    published: str
    summary: str
    source: str

    def to_dict(self) -> dict[str, str]:
        return asdict(self)


class FeedConditionStore:
    """Persist ETag / Last-Modified per feed URL for conditional GETs."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.logger = get_logger()
        self._ensure()

    def _ensure(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.db_path) as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS feed_conditions (
                    feed_url TEXT PRIMARY KEY,
                    etag TEXT,
                    last_modified TEXT,
                    updated_at TEXT
                )
                """
            )
            connection.commit()

    def get(self, feed_url: str) -> tuple[str | None, str | None]:
        with sqlite3.connect(self.db_path) as connection:
            row = connection.execute(
                "SELECT etag, last_modified FROM feed_conditions WHERE feed_url = ?",
                (feed_url,),
            ).fetchone()
        if row is None:
            return None, None
        return row[0], row[1]

    def set(
        self,
        feed_url: str,
        *,
        etag: str | None,
        last_modified: str | None,
    ) -> None:
        with sqlite3.connect(self.db_path) as connection:
            connection.execute(
                """
                INSERT INTO feed_conditions (feed_url, etag, last_modified, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(feed_url) DO UPDATE SET
                    etag = excluded.etag,
                    last_modified = excluded.last_modified,
                    updated_at = excluded.updated_at
                """,
                (
                    feed_url,
                    etag or None,
                    last_modified or None,
                    datetime.now(UTC).isoformat(),
                ),
            )
            connection.commit()


class RSSReader:
    """Fetch and normalize entries from one or more RSS/Atom feeds."""

    def __init__(
        self,
        feeds: list[str],
        *,
        timeout: float = DEFAULT_TIMEOUT,
        max_workers: int = DEFAULT_MAX_WORKERS,
        max_items_per_run: int = DEFAULT_MAX_ITEMS,
        user_agent: str = DEFAULT_USER_AGENT,
        condition_store: FeedConditionStore | None = None,
        session: requests.Session | None = None,
    ) -> None:
        self.feeds = [str(url).strip() for url in feeds if str(url).strip()]
        self.timeout = float(timeout)
        self.max_workers = max(1, int(max_workers))
        self.max_items_per_run = max(0, int(max_items_per_run))
        self.user_agent = user_agent
        self.condition_store = condition_store
        self._session = session or requests.Session()
        self.logger = get_logger()

    def fetch(self) -> list[RSSEntry]:
        """
        Download all configured feeds in parallel and return combined entries.

        A failure of one feed is logged and skipped; other feeds continue.
        Results are truncated to ``max_items_per_run`` (0 = unlimited).
        """
        entries: list[RSSEntry] = []

        if not self.feeds:
            self.logger.warning("RSSReader.fetch: no feeds configured")
            return entries

        workers = min(self.max_workers, len(self.feeds))
        with ThreadPoolExecutor(max_workers=workers) as executor:
            futures = {
                executor.submit(self._fetch_feed, feed_url): feed_url for feed_url in self.feeds
            }
            for future in as_completed(futures):
                feed_url = futures[future]
                try:
                    feed_entries = future.result()
                    entries.extend(feed_entries)
                    self.logger.info(
                        "RSS feed fetched: %s (%s entries)",
                        feed_url,
                        len(feed_entries),
                    )
                except Exception as exc:  # noqa: BLE001 — isolate per-feed failures
                    self.logger.error(
                        "RSS feed failed, skipping: %s (%s)",
                        feed_url,
                        exc,
                    )

        if self.max_items_per_run > 0 and len(entries) > self.max_items_per_run:
            self.logger.info(
                "RSS truncating entries %s → %s (max_items_per_run)",
                len(entries),
                self.max_items_per_run,
            )
            entries = entries[: self.max_items_per_run]

        self.logger.info(
            "RSS fetch complete: feeds=%s entries=%s",
            len(self.feeds),
            len(entries),
        )
        return entries

    def _fetch_feed(self, feed_url: str) -> list[RSSEntry]:
        headers = {
            "User-Agent": self.user_agent,
            "Accept": (
                "application/rss+xml, application/atom+xml, " "application/xml, text/xml, */*"
            ),
        }
        if self.condition_store is not None:
            etag, last_modified = self.condition_store.get(feed_url)
            if etag:
                headers["If-None-Match"] = etag
            if last_modified:
                headers["If-Modified-Since"] = last_modified

        try:
            response = self._session.get(
                feed_url,
                headers=headers,
                timeout=self.timeout,
            )
        except requests.Timeout as exc:
            raise RuntimeError(f"timeout: {exc}") from exc
        except requests.RequestException as exc:
            raise RuntimeError(f"network error: {exc}") from exc

        if response.status_code == 304:
            self.logger.info("RSS feed not modified (304): %s", feed_url)
            return []

        if response.status_code >= 400:
            raise RuntimeError(f"HTTP status {response.status_code}")

        if self.condition_store is not None:
            self.condition_store.set(
                feed_url,
                etag=response.headers.get("ETag"),
                last_modified=response.headers.get("Last-Modified"),
            )

        parsed = feedparser.parse(response.content)

        if getattr(parsed, "bozo", False) and not parsed.entries:
            bozo_exc = getattr(parsed, "bozo_exception", None)
            raise RuntimeError(f"feed parse error: {bozo_exc or 'unknown'}")

        results: list[RSSEntry] = []
        for item in parsed.entries:
            entry = self._normalize_entry(item, feed_url)
            if entry is not None:
                results.append(entry)
        return results

    def _normalize_entry(self, item: Any, feed_url: str) -> RSSEntry | None:
        url = self._first_str(
            getattr(item, "link", None),
            self._id_as_url(item),
        )
        if not url:
            self.logger.warning(
                "Skipping RSS item without url/link (feed=%s)",
                feed_url,
            )
            return None

        title = self._first_str(getattr(item, "title", None)) or "(no title)"
        published = self._first_str(
            getattr(item, "published", None),
            getattr(item, "updated", None),
        )
        summary = self._first_str(
            getattr(item, "summary", None),
            getattr(item, "description", None),
        )

        return RSSEntry(
            title=title,
            url=url,
            published=published,
            summary=summary,
            source=feed_url,
        )

    @staticmethod
    def _id_as_url(item: Any) -> str:
        value = getattr(item, "id", None)
        if isinstance(value, str) and value.startswith(("http://", "https://")):
            return value
        return ""

    @staticmethod
    def _first_str(*values: Any) -> str:
        for value in values:
            if value is None:
                continue
            text = str(value).strip()
            if text:
                return text
        return ""
