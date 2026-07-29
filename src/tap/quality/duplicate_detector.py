"""SQLite-backed duplicate detection for published articles."""

from __future__ import annotations

import hashlib
import sqlite3
from collections.abc import Generator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from tap.logger import get_logger
from tap.quality.similarity import is_similar, similarity_ratio


def make_title_hash(title: str) -> str:
    """SHA-256 of normalized title."""
    normalized = " ".join((title or "").lower().split())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def make_content_hash(content: str) -> str:
    """SHA-256 of normalized content body."""
    normalized = " ".join((content or "").lower().split())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


class DuplicateDetector:
    """
    Detect exact and near-duplicate publications.

    Table ``published_articles`` stores:
    id, title, hash, content_hash, published_at, source, content
    """

    def __init__(
        self,
        db_path: str | Path,
        duplicate_threshold: float = 0.9,
    ) -> None:
        self.db_path = Path(db_path)
        self.duplicate_threshold = float(duplicate_threshold)
        self.logger = get_logger()
        self._batch_contents: list[str] = []

    @contextmanager
    def _connect(self) -> Generator[sqlite3.Connection, None, None]:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def initialize(self) -> bool:
        """Create ``published_articles`` if it does not exist."""
        try:
            with self._connect() as connection:
                connection.execute(
                    """
                    CREATE TABLE IF NOT EXISTS published_articles (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        title TEXT,
                        hash TEXT,
                        content_hash TEXT,
                        published_at TEXT,
                        source TEXT,
                        content TEXT
                    )
                    """
                )
                connection.execute(
                    "CREATE INDEX IF NOT EXISTS idx_published_articles_hash "
                    "ON published_articles(hash)"
                )
                connection.execute(
                    "CREATE INDEX IF NOT EXISTS idx_published_articles_content_hash "
                    "ON published_articles(content_hash)"
                )
            self.logger.info("DuplicateDetector ready: %s", self.db_path)
            return True
        except sqlite3.Error as exc:
            self.logger.error("DuplicateDetector.initialize failed: %s", exc)
            return False
        except Exception as exc:  # noqa: BLE001
            self.logger.exception(
                "DuplicateDetector.initialize failed unexpectedly: %s",
                exc,
            )
            return False

    def check_duplicate(
        self,
        title: str,
        content: str,
    ) -> tuple[bool, str]:
        """
        Return ``(is_duplicate, reason)``.

        Checks:
        1. exact title hash match
        2. exact content hash match
        3. similarity above threshold vs stored/batch content
        """
        title_hash = make_title_hash(title)
        content_hash = make_content_hash(content)

        try:
            with self._connect() as connection:
                row = connection.execute(
                    "SELECT id FROM published_articles WHERE hash = ? LIMIT 1",
                    (title_hash,),
                ).fetchone()
                if row is not None:
                    return True, f"exact title hash match (id={row['id']})"

                row = connection.execute(
                    "SELECT id FROM published_articles WHERE content_hash = ? LIMIT 1",
                    (content_hash,),
                ).fetchone()
                if row is not None:
                    return True, f"exact content_hash match (id={row['id']})"

                rows = connection.execute(
                    "SELECT id, title, content FROM published_articles "
                    "ORDER BY id DESC LIMIT 200"
                ).fetchall()
        except sqlite3.Error as exc:
            self.logger.error("DuplicateDetector.check_duplicate failed: %s", exc)
            return False, ""

        for row in rows:
            stored = row["content"] or row["title"] or ""
            ratio = similarity_ratio(content, stored)
            if ratio > self.duplicate_threshold:
                return (
                    True,
                    f"similarity {ratio:.2%} with article id={row['id']} "
                    f"(threshold={self.duplicate_threshold:.0%})",
                )

        for batch_text in self._batch_contents:
            if is_similar(content, batch_text, self.duplicate_threshold):
                ratio = similarity_ratio(content, batch_text)
                return (
                    True,
                    f"similarity {ratio:.2%} with item in current batch "
                    f"(threshold={self.duplicate_threshold:.0%})",
                )

        return False, ""

    def remember_batch_content(self, content: str) -> None:
        """Track content inside the current pipeline run."""
        text = (content or "").strip()
        if text:
            self._batch_contents.append(text)

    def save_article(
        self,
        title: str,
        content: str,
        source: str = "",
    ) -> bool:
        """Persist a successfully published article for future dedup."""
        try:
            with self._connect() as connection:
                connection.execute(
                    """
                    INSERT INTO published_articles (
                        title, hash, content_hash, published_at, source, content
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        title or "",
                        make_title_hash(title),
                        make_content_hash(content),
                        datetime.now(UTC).isoformat(),
                        source or "",
                        content or "",
                    ),
                )
            self.remember_batch_content(content)
            self.logger.info("DuplicateDetector: saved article title=%r", title)
            return True
        except sqlite3.Error as exc:
            self.logger.error("DuplicateDetector.save_article failed: %s", exc)
            return False
        except Exception as exc:  # noqa: BLE001
            self.logger.exception(
                "DuplicateDetector.save_article failed unexpectedly: %s",
                exc,
            )
            return False

    def recent_contents(self, limit: int = 100) -> list[str]:
        """Return recent article bodies for uniqueness scoring."""
        try:
            with self._connect() as connection:
                rows = connection.execute(
                    "SELECT content, title FROM published_articles "
                    "ORDER BY id DESC LIMIT ?",
                    (max(0, int(limit)),),
                ).fetchall()
            values = [str(row["content"] or row["title"] or "") for row in rows]
            return [item for item in values if item.strip()] + list(self._batch_contents)
        except sqlite3.Error as exc:
            self.logger.error("DuplicateDetector.recent_contents failed: %s", exc)
            return list(self._batch_contents)
