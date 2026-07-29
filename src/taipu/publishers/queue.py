"""SQLite publication queue (queue.db)."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from taipu.logger import get_logger

QUEUE_SCHEMA = """
CREATE TABLE IF NOT EXISTS publication_queue (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    platform TEXT NOT NULL,
    content_url TEXT NOT NULL,
    title TEXT NOT NULL DEFAULT '',
    payload_json TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    attempts INTEGER NOT NULL DEFAULT 0,
    max_attempts INTEGER NOT NULL DEFAULT 3,
    next_retry_at TEXT NOT NULL DEFAULT '',
    last_error TEXT NOT NULL DEFAULT '',
    result_url TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    published_at TEXT NOT NULL DEFAULT '',
    duration REAL NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_queue_status ON publication_queue(status);
CREATE INDEX IF NOT EXISTS idx_queue_platform ON publication_queue(platform);
CREATE INDEX IF NOT EXISTS idx_queue_retry ON publication_queue(status, next_retry_at);
"""


@dataclass
class QueueItem:
    id: int
    platform: str
    content_url: str
    title: str
    payload_json: str
    status: str
    attempts: int
    max_attempts: int
    next_retry_at: str
    last_error: str
    result_url: str
    created_at: str
    updated_at: str
    published_at: str
    duration: float

    def payload(self) -> dict[str, Any]:
        try:
            data = json.loads(self.payload_json)
        except json.JSONDecodeError:
            return {}
        return data if isinstance(data, dict) else {}

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "platform": self.platform,
            "content_url": self.content_url,
            "title": self.title,
            "status": self.status,
            "attempts": self.attempts,
            "max_attempts": self.max_attempts,
            "next_retry_at": self.next_retry_at,
            "last_error": self.last_error,
            "result_url": self.result_url,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "published_at": self.published_at,
            "duration": self.duration,
        }


class PublicationQueue:
    """Persist multi-platform publish jobs in ``queue.db``."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.logger = get_logger()

    @staticmethod
    def _now() -> str:
        return datetime.now(UTC).isoformat()

    @contextmanager
    def connect(self) -> Generator[sqlite3.Connection, None, None]:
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
        try:
            with self.connect() as connection:
                connection.executescript(QUEUE_SCHEMA)
            self.logger.info("Publication queue ready: %s", self.db_path)
            return True
        except (sqlite3.Error, OSError) as exc:
            self.logger.error("Publication queue initialize failed: %s", exc)
            return False

    def enqueue(
        self,
        *,
        platform: str,
        content_url: str,
        title: str,
        payload: dict[str, Any],
        max_attempts: int = 3,
    ) -> int:
        now = self._now()
        with self.connect() as connection:
            cursor = connection.execute(
                """
                INSERT INTO publication_queue (
                    platform, content_url, title, payload_json, status,
                    attempts, max_attempts, next_retry_at, last_error,
                    result_url, created_at, updated_at, published_at, duration
                ) VALUES (?, ?, ?, ?, 'pending', 0, ?, '', '', '', ?, ?, '', 0)
                """,
                (
                    platform,
                    content_url,
                    title or "",
                    json.dumps(payload, ensure_ascii=False),
                    int(max_attempts),
                    now,
                    now,
                ),
            )
            job_id = int(cursor.lastrowid)
        self.logger.info(
            "PublicationQueue: enqueued id=%s platform=%s url=%s",
            job_id,
            platform,
            content_url,
        )
        return job_id

    def claim(self, job_id: int) -> QueueItem | None:
        now = self._now()
        with self.connect() as connection:
            connection.execute(
                """
                UPDATE publication_queue
                SET status = 'processing', updated_at = ?
                WHERE id = ? AND status IN ('pending', 'retry')
                """,
                (now, int(job_id)),
            )
            row = connection.execute(
                "SELECT * FROM publication_queue WHERE id = ?",
                (int(job_id),),
            ).fetchone()
        if row is None or str(row["status"]) != "processing":
            return None
        return self._row_to_item(row)

    def mark_published(
        self,
        job_id: int,
        *,
        result_url: str = "",
        duration: float = 0.0,
        published_at: str | None = None,
    ) -> None:
        now = self._now()
        with self.connect() as connection:
            connection.execute(
                """
                UPDATE publication_queue
                SET status = 'published',
                    result_url = ?,
                    duration = ?,
                    published_at = ?,
                    updated_at = ?,
                    last_error = ''
                WHERE id = ?
                """,
                (
                    result_url or "",
                    float(duration or 0.0),
                    published_at or now,
                    now,
                    int(job_id),
                ),
            )

    def mark_retry(
        self,
        job_id: int,
        *,
        attempts: int,
        next_retry_at: str,
        error: str,
        duration: float = 0.0,
    ) -> None:
        now = self._now()
        with self.connect() as connection:
            connection.execute(
                """
                UPDATE publication_queue
                SET status = 'retry',
                    attempts = ?,
                    next_retry_at = ?,
                    last_error = ?,
                    duration = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    int(attempts),
                    next_retry_at or "",
                    (error or "")[:1000],
                    float(duration or 0.0),
                    now,
                    int(job_id),
                ),
            )

    def mark_failed(
        self,
        job_id: int,
        *,
        attempts: int,
        error: str,
        duration: float = 0.0,
    ) -> None:
        now = self._now()
        with self.connect() as connection:
            connection.execute(
                """
                UPDATE publication_queue
                SET status = 'failed',
                    attempts = ?,
                    last_error = ?,
                    duration = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    int(attempts),
                    (error or "")[:1000],
                    float(duration or 0.0),
                    now,
                    int(job_id),
                ),
            )

    def due_jobs(self, limit: int = 50) -> list[QueueItem]:
        now = self._now()
        with self.connect() as connection:
            rows = connection.execute(
                """
                SELECT * FROM publication_queue
                WHERE status = 'pending'
                   OR (status = 'retry' AND (next_retry_at = '' OR next_retry_at <= ?))
                ORDER BY id ASC
                LIMIT ?
                """,
                (now, int(limit)),
            ).fetchall()
        return [self._row_to_item(row) for row in rows]

    def jobs_for_content(self, content_url: str) -> list[QueueItem]:
        with self.connect() as connection:
            rows = connection.execute(
                """
                SELECT * FROM publication_queue
                WHERE content_url = ?
                ORDER BY id ASC
                """,
                (content_url,),
            ).fetchall()
        return [self._row_to_item(row) for row in rows]

    def platform_stats(self) -> dict[str, Any]:
        with self.connect() as connection:
            rows = connection.execute(
                """
                SELECT platform,
                       status,
                       COUNT(*) AS cnt,
                       AVG(duration) AS avg_duration
                FROM publication_queue
                GROUP BY platform, status
                """
            ).fetchall()
            retries = connection.execute(
                "SELECT COUNT(*) AS c FROM publication_queue WHERE attempts > 0"
            ).fetchone()
            errors = connection.execute(
                "SELECT COUNT(*) AS c FROM publication_queue WHERE status = 'failed'"
            ).fetchone()
        platforms: dict[str, dict[str, Any]] = {}
        for row in rows:
            platform = str(row["platform"])
            bucket = platforms.setdefault(
                platform,
                {
                    "published": 0,
                    "failed": 0,
                    "pending": 0,
                    "retry": 0,
                    "processing": 0,
                    "avg_duration": 0.0,
                },
            )
            status = str(row["status"])
            bucket[status] = int(row["cnt"] or 0)
            if status == "published" and row["avg_duration"] is not None:
                bucket["avg_duration"] = round(float(row["avg_duration"]), 3)
        return {
            "platforms": platforms,
            "retries": int(retries["c"] if retries else 0),
            "errors": int(errors["c"] if errors else 0),
        }

    @staticmethod
    def _row_to_item(row: sqlite3.Row) -> QueueItem:
        return QueueItem(
            id=int(row["id"]),
            platform=str(row["platform"]),
            content_url=str(row["content_url"]),
            title=str(row["title"] or ""),
            payload_json=str(row["payload_json"] or "{}"),
            status=str(row["status"]),
            attempts=int(row["attempts"] or 0),
            max_attempts=int(row["max_attempts"] or 3),
            next_retry_at=str(row["next_retry_at"] or ""),
            last_error=str(row["last_error"] or ""),
            result_url=str(row["result_url"] or ""),
            created_at=str(row["created_at"] or ""),
            updated_at=str(row["updated_at"] or ""),
            published_at=str(row["published_at"] or ""),
            duration=float(row["duration"] or 0.0),
        )
