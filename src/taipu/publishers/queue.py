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
    duration REAL NOT NULL DEFAULT 0,
    part_index INTEGER NOT NULL DEFAULT 1,
    parts_total INTEGER NOT NULL DEFAULT 1,
    parent_publication_id INTEGER,
    reply_to_message_id INTEGER,
    message_id INTEGER
);

CREATE INDEX IF NOT EXISTS idx_queue_status ON publication_queue(status);
CREATE INDEX IF NOT EXISTS idx_queue_platform ON publication_queue(platform);
CREATE INDEX IF NOT EXISTS idx_queue_retry ON publication_queue(status, next_retry_at);
CREATE INDEX IF NOT EXISTS idx_queue_parent ON publication_queue(parent_publication_id);
"""

# Statuses that drain_retries must never re-queue automatically.
_DRAIN_SKIP = frozenset({"failed_permanent", "needs_manual_review"})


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
    part_index: int = 1
    parts_total: int = 1
    parent_publication_id: int | None = None
    reply_to_message_id: int | None = None
    message_id: int | None = None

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
            "part_index": self.part_index,
            "parts_total": self.parts_total,
            "parent_publication_id": self.parent_publication_id,
            "reply_to_message_id": self.reply_to_message_id,
            "message_id": self.message_id,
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
                self._migrate_queue(connection)
            self.logger.info("Publication queue ready: %s", self.db_path)
            return True
        except (sqlite3.Error, OSError) as exc:
            self.logger.error("Publication queue initialize failed: %s", exc)
            return False

    @staticmethod
    def _migrate_queue(connection: sqlite3.Connection) -> None:
        """Add part / reply columns on existing queue databases."""
        columns = {
            str(row[1])
            for row in connection.execute("PRAGMA table_info(publication_queue)").fetchall()
        }
        migrations = (
            ("part_index", "INTEGER NOT NULL DEFAULT 1"),
            ("parts_total", "INTEGER NOT NULL DEFAULT 1"),
            ("parent_publication_id", "INTEGER"),
            ("reply_to_message_id", "INTEGER"),
            ("message_id", "INTEGER"),
        )
        for name, typedef in migrations:
            if name not in columns:
                connection.execute(f"ALTER TABLE publication_queue ADD COLUMN {name} {typedef}")
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_queue_parent ON publication_queue(parent_publication_id)"
        )

    def enqueue(
        self,
        *,
        platform: str,
        content_url: str,
        title: str,
        payload: dict[str, Any],
        max_attempts: int = 3,
        status: str = "pending",
        part_index: int = 1,
        parts_total: int = 1,
        parent_publication_id: int | None = None,
        reply_to_message_id: int | None = None,
    ) -> int:
        now = self._now()
        with self.connect() as connection:
            cursor = connection.execute(
                """
                INSERT INTO publication_queue (
                    platform, content_url, title, payload_json, status,
                    attempts, max_attempts, next_retry_at, last_error,
                    result_url, created_at, updated_at, published_at, duration,
                    part_index, parts_total, parent_publication_id,
                    reply_to_message_id, message_id
                ) VALUES (?, ?, ?, ?, ?, 0, ?, '', '', '', ?, ?, '', 0, ?, ?, ?, ?, NULL)
                """,
                (
                    platform,
                    content_url,
                    title or "",
                    json.dumps(payload, ensure_ascii=False),
                    status,
                    int(max_attempts),
                    now,
                    now,
                    int(part_index),
                    int(parts_total),
                    parent_publication_id,
                    reply_to_message_id,
                ),
            )
            job_id = int(cursor.lastrowid)
        self.logger.info(
            "PublicationQueue: enqueued id=%s platform=%s url=%s part=%s/%s status=%s",
            job_id,
            platform,
            content_url,
            part_index,
            parts_total,
            status,
        )
        return job_id

    def claim(self, job_id: int) -> QueueItem | None:
        now = self._now()
        with self.connect() as connection:
            connection.execute(
                """
                UPDATE publication_queue
                SET status = 'processing', updated_at = ?
                WHERE id = ? AND status IN ('pending', 'retry', 'unknown')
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
        message_id: int | None = None,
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
                    last_error = '',
                    message_id = COALESCE(?, message_id)
                WHERE id = ?
                """,
                (
                    result_url or "",
                    float(duration or 0.0),
                    published_at or now,
                    now,
                    message_id,
                    int(job_id),
                ),
            )

    def mark_partially_published(
        self,
        job_id: int,
        *,
        parts_done: int,
        parts_total: int,
        result_url: str = "",
        duration: float = 0.0,
        message_id: int | None = None,
    ) -> None:
        now = self._now()
        note = f"parts_published={int(parts_done)}/{int(parts_total)}"
        with self.connect() as connection:
            connection.execute(
                """
                UPDATE publication_queue
                SET status = 'partially_published',
                    result_url = CASE WHEN ? != '' THEN ? ELSE result_url END,
                    duration = ?,
                    updated_at = ?,
                    last_error = ?,
                    message_id = COALESCE(?, message_id)
                WHERE id = ?
                """,
                (
                    result_url or "",
                    result_url or "",
                    float(duration or 0.0),
                    now,
                    note,
                    message_id,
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

    def mark_unknown(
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
                SET status = 'unknown',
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

    def mark_needs_manual_review(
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
                SET status = 'needs_manual_review',
                    attempts = ?,
                    last_error = ?,
                    duration = ?,
                    updated_at = ?,
                    next_retry_at = ''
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

    def mark_failed_permanent(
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
                SET status = 'failed_permanent',
                    attempts = ?,
                    last_error = ?,
                    duration = ?,
                    updated_at = ?,
                    next_retry_at = ''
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

    def activate_next_part(
        self,
        *,
        parent_publication_id: int,
        next_part_index: int,
        reply_to_message_id: int,
    ) -> int | None:
        """Unfreeze ``waiting_part`` N and attach reply_to from the previous part."""
        now = self._now()
        with self.connect() as connection:
            row = connection.execute(
                """
                SELECT id FROM publication_queue
                WHERE parent_publication_id = ?
                  AND part_index = ?
                  AND status = 'waiting_part'
                """,
                (int(parent_publication_id), int(next_part_index)),
            ).fetchone()
            if row is None:
                return None
            job_id = int(row["id"])
            connection.execute(
                """
                UPDATE publication_queue
                SET status = 'pending',
                    reply_to_message_id = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (int(reply_to_message_id), now, job_id),
            )
        return job_id

    def sibling_parts(self, item: QueueItem) -> list[QueueItem]:
        """Return all parts of the same publication (including ``item``)."""
        parent_id = item.parent_publication_id or item.id
        with self.connect() as connection:
            rows = connection.execute(
                """
                SELECT * FROM publication_queue
                WHERE id = ? OR parent_publication_id = ?
                ORDER BY part_index ASC, id ASC
                """,
                (int(parent_id), int(parent_id)),
            ).fetchall()
        return [self._row_to_item(row) for row in rows]

    def parts_published_count(self, item: QueueItem) -> tuple[int, int]:
        siblings = self.sibling_parts(item)
        done = sum(1 for s in siblings if s.status == "published")
        total = int(item.parts_total or len(siblings) or 1)
        return done, total

    def due_jobs(self, limit: int = 50) -> list[QueueItem]:
        now = self._now()
        with self.connect() as connection:
            rows = connection.execute(
                """
                SELECT * FROM publication_queue
                WHERE status = 'pending'
                   OR (status = 'retry' AND (next_retry_at = '' OR next_retry_at <= ?))
                   OR (status = 'unknown' AND (next_retry_at = '' OR next_retry_at <= ?))
                ORDER BY id ASC
                LIMIT ?
                """,
                (now, now, int(limit)),
            ).fetchall()
        return [self._row_to_item(row) for row in rows]

    def drain_retries(self, limit: int = 50) -> list[QueueItem]:
        """
        Re-queue exhausted ``failed`` jobs as ``pending`` for a manual cycle.

        Skips ``failed_permanent`` and ``needs_manual_review``.
        """
        now = self._now()
        requeued: list[QueueItem] = []
        with self.connect() as connection:
            rows = connection.execute(
                """
                SELECT * FROM publication_queue
                WHERE status = 'failed'
                ORDER BY id ASC
                LIMIT ?
                """,
                (int(limit),),
            ).fetchall()
            for row in rows:
                status = str(row["status"])
                if status in _DRAIN_SKIP:
                    continue
                job_id = int(row["id"])
                connection.execute(
                    """
                    UPDATE publication_queue
                    SET status = 'pending',
                        attempts = 0,
                        next_retry_at = '',
                        last_error = '',
                        updated_at = ?
                    WHERE id = ? AND status = 'failed'
                    """,
                    (now, job_id),
                )
                updated = connection.execute(
                    "SELECT * FROM publication_queue WHERE id = ?",
                    (job_id,),
                ).fetchone()
                if updated is not None and str(updated["status"]) == "pending":
                    requeued.append(self._row_to_item(updated))
        return requeued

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

    def get(self, job_id: int) -> QueueItem | None:
        with self.connect() as connection:
            row = connection.execute(
                "SELECT * FROM publication_queue WHERE id = ?",
                (int(job_id),),
            ).fetchone()
        return self._row_to_item(row) if row is not None else None

    def set_parent_publication_id(self, job_id: int, parent_id: int) -> None:
        now = self._now()
        with self.connect() as connection:
            connection.execute(
                """
                UPDATE publication_queue
                SET parent_publication_id = ?, updated_at = ?
                WHERE id = ?
                """,
                (int(parent_id), now, int(job_id)),
            )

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
                """
                SELECT COUNT(*) AS c FROM publication_queue
                WHERE status IN ('failed', 'failed_permanent', 'needs_manual_review')
                """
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
        keys = set(row.keys())

        def _opt_int(name: str) -> int | None:
            if name not in keys:
                return None
            value = row[name]
            if value is None:
                return None
            return int(value)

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
            part_index=int(
                row["part_index"] if "part_index" in keys and row["part_index"] is not None else 1
            ),
            parts_total=int(
                row["parts_total"]
                if "parts_total" in keys and row["parts_total"] is not None
                else 1
            ),
            parent_publication_id=_opt_int("parent_publication_id"),
            reply_to_message_id=_opt_int("reply_to_message_id"),
            message_id=_opt_int("message_id"),
        )
