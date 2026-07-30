"""RSS feed reader: requests + feedparser, ETag/Last-Modified, parallel fetch."""

from __future__ import annotations

import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any

import feedparser
import requests

from taipu.db import connect_sqlite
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


@dataclass
class PendingFeedCondition:
    """ETag / Last-Modified to commit only after entries are processed."""

    feed_url: str
    etag: str | None
    last_modified: str | None


class FeedConditionStore:
    """Persist ETag / Last-Modified per feed URL for conditional GETs."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.logger = get_logger()
        self._ensure()

    def _connect(self) -> sqlite3.Connection:
        return connect_sqlite(self.db_path)

    def _ensure(self) -> None:
        connection = self._connect()
        try:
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
        finally:
            connection.close()

    def get(self, feed_url: str) -> tuple[str | None, str | None]:
        connection = self._connect()
        try:
            row = connection.execute(
                "SELECT etag, last_modified FROM feed_conditions WHERE feed_url = ?",
                (feed_url,),
            ).fetchone()
        finally:
            connection.close()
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
        connection = self._connect()
        try:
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
        finally:
            connection.close()

    def commit_many(self, pending: list[PendingFeedCondition]) -> None:
        """Persist a batch of conditions after a successful processing run."""
        for item in pending:
            self.set(
                item.feed_url,
                etag=item.etag,
                last_modified=item.last_modified,
            )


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
        # Injected session is for tests only; production uses one session per thread.
        self._injected_session = session
        self._local = threading.local()
        self._sessions: list[requests.Session] = []
        self._sessions_lock = threading.Lock()
        self._executor: ThreadPoolExecutor | None = None
        self._closed = False
        self.logger = get_logger()
        self.pending_conditions: list[PendingFeedCondition] = []
        self._entries_by_feed: dict[str, list[RSSEntry]] = {}
        self._selected_urls: set[str] = set()

    def _ensure_open(self) -> None:
        if self._closed:
            raise RuntimeError("RSSReader is closed")

    def _thread_session(self) -> requests.Session:
        self._ensure_open()
        if self._injected_session is not None:
            return self._injected_session
        session = getattr(self._local, "session", None)
        if session is None:
            session = requests.Session()
            self._local.session = session
            with self._sessions_lock:
                if session not in self._sessions:
                    self._sessions.append(session)
        return session

    def _get_executor(self) -> ThreadPoolExecutor:
        self._ensure_open()
        if self._executor is None:
            workers = min(self.max_workers, max(1, len(self.feeds) or 1))
            self._executor = ThreadPoolExecutor(max_workers=workers)
        return self._executor

    def close(self) -> None:
        """Close all registered HTTP sessions and shut down the thread pool."""
        if self._closed:
            return
        self._closed = True
        if self._executor is not None:
            self._executor.shutdown(wait=True, cancel_futures=True)
            self._executor = None
        with self._sessions_lock:
            count = len(self._sessions)
            for session in self._sessions:
                try:
                    session.close()
                except Exception:  # noqa: BLE001
                    self.logger.exception("RSSReader.close: session close failed")
            self._sessions.clear()
        if hasattr(self._local, "session"):
            del self._local.session
        self.logger.debug("RSSReader.close: closed %s session(s)", count)

    def __enter__(self) -> RSSReader:
        return self

    def __exit__(self, *_args: object) -> None:
        self.close()

    def fetch(self) -> list[RSSEntry]:
        """
        Download all configured feeds in parallel and return combined entries.

        A failure of one feed is logged and skipped; other feeds continue.
        ETag / Last-Modified are staged in ``pending_conditions`` and must be
        committed via ``commit_conditions()`` only after items are processed.
        Selection is deterministic: per-feed newest-first, then round-robin.
        """
        self._ensure_open()
        self.pending_conditions = []
        self._entries_by_feed = {feed: [] for feed in self.feeds}
        self._selected_urls = set()
        by_feed: dict[str, list[RSSEntry]] = {feed: [] for feed in self.feeds}

        if not self.feeds:
            self.logger.warning("RSSReader.fetch: no feeds configured")
            return []

        executor = self._get_executor()
        futures = {executor.submit(self._fetch_feed, feed_url): feed_url for feed_url in self.feeds}
        for future in as_completed(futures):
            feed_url = futures[future]
            try:
                feed_entries, pending = future.result()
                by_feed[feed_url] = feed_entries
                if pending is not None:
                    self.pending_conditions.append(pending)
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

        self._entries_by_feed = by_feed
        entries = self._select_entries(by_feed)
        self._selected_urls = {entry.url for entry in entries}
        self.logger.info(
            "RSS fetch complete: feeds=%s entries=%s pending_conditions=%s",
            len(self.feeds),
            len(entries),
            len(self.pending_conditions),
        )
        return entries

    def commit_conditions(self) -> None:
        """
        Persist staged ETag / Last-Modified after entries were processed.

        Skips feeds that still have unselected leftovers (max_items truncation)
        so a later run can fetch them again instead of getting a silent 304.
        """
        if self.condition_store is None or not self.pending_conditions:
            return
        committed = 0
        for pending in self.pending_conditions:
            feed_entries = self._entries_by_feed.get(pending.feed_url) or []
            leftovers = [entry for entry in feed_entries if entry.url not in self._selected_urls]
            if leftovers:
                self.logger.info(
                    "RSS skip ETag commit for %s (%s leftover item(s))",
                    pending.feed_url,
                    len(leftovers),
                )
                continue
            self.condition_store.set(
                pending.feed_url,
                etag=pending.etag,
                last_modified=pending.last_modified,
            )
            committed += 1
        self.logger.info("RSS committed %s feed condition(s)", committed)
        self.pending_conditions = []

    def _select_entries(self, by_feed: dict[str, list[RSSEntry]]) -> list[RSSEntry]:
        """Newest-first within each feed, then round-robin across feed order."""
        queues: list[list[RSSEntry]] = []
        for feed_url in self.feeds:
            items = list(by_feed.get(feed_url) or [])
            items.sort(key=_entry_sort_key, reverse=True)
            queues.append(items)

        selected: list[RSSEntry] = []
        limit = self.max_items_per_run
        while queues and (limit <= 0 or len(selected) < limit):
            progressed = False
            next_queues: list[list[RSSEntry]] = []
            for queue in queues:
                if not queue:
                    continue
                if limit > 0 and len(selected) >= limit:
                    next_queues.append(queue)
                    continue
                selected.append(queue.pop(0))
                progressed = True
                if queue:
                    next_queues.append(queue)
            queues = next_queues
            if not progressed:
                break

        if limit > 0 and sum(len(v) for v in by_feed.values()) > len(selected):
            self.logger.info(
                "RSS selected %s entries via round-robin (max_items_per_run=%s)",
                len(selected),
                limit,
            )
        return selected

    def _fetch_feed(self, feed_url: str) -> tuple[list[RSSEntry], PendingFeedCondition | None]:
        headers = {
            "User-Agent": self.user_agent,
            "Accept": ("application/rss+xml, application/atom+xml, application/xml, text/xml, */*"),
        }
        if self.condition_store is not None:
            etag, last_modified = self.condition_store.get(feed_url)
            if etag:
                headers["If-None-Match"] = etag
            if last_modified:
                headers["If-Modified-Since"] = last_modified

        session = self._thread_session()
        try:
            response = session.get(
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
            return [], None

        if response.status_code >= 400:
            raise RuntimeError(f"HTTP status {response.status_code}")

        # Stage headers only — commit after pipeline finishes processing.
        pending = PendingFeedCondition(
            feed_url=feed_url,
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
        return results, pending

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


def _entry_sort_key(entry: RSSEntry) -> tuple[float, str]:
    """Sort key: parsed published timestamp (0 if unknown), then URL."""
    stamp = 0.0
    raw = (entry.published or "").strip()
    if raw:
        try:
            parsed = parsedate_to_datetime(raw)
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=UTC)
            stamp = parsed.timestamp()
        except (TypeError, ValueError, IndexError, OverflowError):
            try:
                parsed_iso = datetime.fromisoformat(raw.replace("Z", "+00:00"))
                if parsed_iso.tzinfo is None:
                    parsed_iso = parsed_iso.replace(tzinfo=UTC)
                stamp = parsed_iso.timestamp()
            except ValueError:
                stamp = 0.0
    return stamp, entry.url or ""
