"""RSS feed reader powered by feedparser."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

import feedparser

from taipu.logger import get_logger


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


class RSSReader:
    """Fetch and normalize entries from one or more RSS/Atom feeds."""

    def __init__(self, feeds: list[str]) -> None:
        self.feeds = [str(url).strip() for url in feeds if str(url).strip()]
        self.logger = get_logger()

    def fetch(self) -> list[RSSEntry]:
        """
        Download all configured feeds and return combined entries.

        A failure of one feed is logged and skipped; other feeds continue.
        """
        entries: list[RSSEntry] = []

        if not self.feeds:
            self.logger.warning("RSSReader.fetch: no feeds configured")
            return entries

        for feed_url in self.feeds:
            try:
                feed_entries = self._fetch_feed(feed_url)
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
                continue

        self.logger.info(
            "RSS fetch complete: feeds=%s entries=%s",
            len(self.feeds),
            len(entries),
        )
        return entries

    def _fetch_feed(self, feed_url: str) -> list[RSSEntry]:
        parsed = feedparser.parse(feed_url)

        # bozo means the document was ill-formed; still try to read entries
        if getattr(parsed, "bozo", False) and not parsed.entries:
            bozo_exc = getattr(parsed, "bozo_exception", None)
            raise RuntimeError(f"feed parse error: {bozo_exc or 'unknown'}")

        status = getattr(parsed, "status", None)
        if status is not None and int(status) >= 400:
            raise RuntimeError(f"HTTP status {status}")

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
