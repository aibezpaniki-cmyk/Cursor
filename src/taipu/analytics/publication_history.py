"""SQLite memory of published AI-processed articles."""

from __future__ import annotations

import sqlite3
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from taipu.logger import get_logger


@dataclass(slots=True)
class HistoryRecord:
    """One remembered publication."""

    id: int | None
    source: str
    title: str
    summary: str
    content: str
    published_at: str
    provider: str
    model: str
    quality_score: float
    duplicate_score: float
    rewrite_time: float
    topic: str = "Другое"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class PublicationHistory:
    """Persist publication memory for analytics."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.logger = get_logger()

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
        """Create the publication history table if needed."""
        try:
            with self._connect() as connection:
                connection.execute(
                    """
                    CREATE TABLE IF NOT EXISTS publication_history (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        source TEXT,
                        title TEXT,
                        summary TEXT,
                        content TEXT,
                        published_at TEXT,
                        provider TEXT,
                        model TEXT,
                        quality_score REAL,
                        duplicate_score REAL,
                        rewrite_time REAL,
                        topic TEXT
                    )
                    """
                )
            self.logger.info("PublicationHistory ready: %s", self.db_path)
            return True
        except sqlite3.Error as exc:
            self.logger.error("PublicationHistory.initialize failed: %s", exc)
            return False
        except Exception as exc:  # noqa: BLE001
            self.logger.exception(
                "PublicationHistory.initialize failed unexpectedly: %s",
                exc,
            )
            return False

    def add(
        self,
        *,
        source: str,
        title: str,
        summary: str,
        content: str,
        provider: str,
        model: str,
        quality_score: float,
        duplicate_score: float,
        rewrite_time: float,
        topic: str = "Другое",
        published_at: str | None = None,
    ) -> bool:
        """Insert one publication memory row."""
        stamp = published_at or datetime.now(UTC).isoformat()
        try:
            with self._connect() as connection:
                connection.execute(
                    """
                    INSERT INTO publication_history (
                        source, title, summary, content, published_at,
                        provider, model, quality_score, duplicate_score,
                        rewrite_time, topic
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        source or "",
                        title or "",
                        summary or "",
                        content or "",
                        stamp,
                        provider or "",
                        model or "",
                        float(quality_score),
                        float(duplicate_score),
                        float(rewrite_time),
                        topic or "Другое",
                    ),
                )
            self.logger.info("PublicationHistory: saved %r", title)
            return True
        except sqlite3.Error as exc:
            self.logger.error("PublicationHistory.add failed: %s", exc)
            return False
        except Exception as exc:  # noqa: BLE001
            self.logger.exception("PublicationHistory.add failed unexpectedly: %s", exc)
            return False

    def all_records(self, limit: int = 1000) -> list[HistoryRecord]:
        """Return newest history rows."""
        try:
            with self._connect() as connection:
                rows = connection.execute(
                    """
                    SELECT id, source, title, summary, content, published_at,
                           provider, model, quality_score, duplicate_score,
                           rewrite_time, topic
                    FROM publication_history
                    ORDER BY id DESC
                    LIMIT ?
                    """,
                    (max(0, int(limit)),),
                ).fetchall()
            return [
                HistoryRecord(
                    id=int(row["id"]),
                    source=row["source"] or "",
                    title=row["title"] or "",
                    summary=row["summary"] or "",
                    content=row["content"] or "",
                    published_at=row["published_at"] or "",
                    provider=row["provider"] or "",
                    model=row["model"] or "",
                    quality_score=float(row["quality_score"] or 0),
                    duplicate_score=float(row["duplicate_score"] or 0),
                    rewrite_time=float(row["rewrite_time"] or 0),
                    topic=row["topic"] or "Другое",
                )
                for row in rows
            ]
        except sqlite3.Error as exc:
            self.logger.error("PublicationHistory.all_records failed: %s", exc)
            return []

    def count(self) -> int:
        """Return total remembered publications."""
        try:
            with self._connect() as connection:
                row = connection.execute(
                    "SELECT COUNT(*) AS total FROM publication_history"
                ).fetchone()
            return int(row["total"]) if row else 0
        except sqlite3.Error as exc:
            self.logger.error("PublicationHistory.count failed: %s", exc)
            return 0
