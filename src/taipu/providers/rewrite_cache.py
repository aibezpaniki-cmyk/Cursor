"""SQLite cache for LLM rewrite results."""

from __future__ import annotations

import hashlib
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

from taipu.db import connect_sqlite
from taipu.logger import get_logger

DEFAULT_TTL_HOURS = 168  # 7 days


class RewriteCache:
    """
    Persist rewritten text keyed by sha256(model + prompt_version + prompt + content).

    Entries older than ``ttl_hours`` are treated as misses.
    """

    def __init__(
        self,
        db_path: str | Path,
        *,
        ttl_hours: float = DEFAULT_TTL_HOURS,
    ) -> None:
        self.db_path = Path(db_path)
        self.ttl_hours = max(0.0, float(ttl_hours))
        self.logger = get_logger()
        self._ensure()
        self.purge_expired()

    def _connect(self) -> sqlite3.Connection:
        return connect_sqlite(self.db_path)

    def _ensure(self) -> None:
        connection = self._connect()
        try:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS rewrite_cache (
                    cache_key TEXT PRIMARY KEY,
                    model TEXT,
                    prompt_version TEXT,
                    prompt_name TEXT,
                    content_hash TEXT,
                    result_text TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            connection.commit()
        finally:
            connection.close()

    def purge_expired(self) -> int:
        """Delete rows older than ``ttl_hours``. Returns number of deleted rows."""
        if self.ttl_hours <= 0:
            return 0
        cutoff = (datetime.now(UTC) - timedelta(hours=self.ttl_hours)).isoformat()
        connection = self._connect()
        try:
            cursor = connection.execute(
                "DELETE FROM rewrite_cache WHERE created_at < ?",
                (cutoff,),
            )
            deleted = int(cursor.rowcount or 0)
            connection.commit()
        finally:
            connection.close()
        if deleted:
            self.logger.info("RewriteCache: purged %s expired entries", deleted)
        return deleted

    @staticmethod
    def make_key(
        model: str,
        prompt_version: str,
        prompt: str,
        content: str,
    ) -> str:
        payload = f"{model}\0{prompt_version}\0{prompt}\0{content}"
        return hashlib.sha256(payload.encode()).hexdigest()

    def get(
        self,
        *,
        model: str,
        prompt_version: str,
        prompt: str,
        content: str,
    ) -> str | None:
        key = self.make_key(model, prompt_version, prompt, content)
        connection = self._connect()
        try:
            row = connection.execute(
                "SELECT result_text, created_at FROM rewrite_cache WHERE cache_key = ?",
                (key,),
            ).fetchone()
        finally:
            connection.close()
        if row is None:
            return None
        result_text, created_at = str(row[0]), str(row[1] or "")
        if self.ttl_hours > 0 and created_at:
            try:
                created = datetime.fromisoformat(created_at)
                if created.tzinfo is None:
                    created = created.replace(tzinfo=UTC)
                age = datetime.now(UTC) - created.astimezone(UTC)
                if age > timedelta(hours=self.ttl_hours):
                    self.logger.info(
                        "RewriteCache: expired key=%s… age_h=%.1f",
                        key[:12],
                        age.total_seconds() / 3600.0,
                    )
                    return None
            except ValueError:
                return None
        self.logger.info("RewriteCache: hit key=%s…", key[:12])
        return result_text

    def set(
        self,
        *,
        model: str,
        prompt_version: str,
        prompt: str,
        content: str,
        result_text: str,
        prompt_name: str = "",
    ) -> None:
        key = self.make_key(model, prompt_version, prompt, content)
        content_hash = hashlib.sha256(content.encode()).hexdigest()
        connection = self._connect()
        try:
            connection.execute(
                """
                INSERT INTO rewrite_cache (
                    cache_key, model, prompt_version, prompt_name,
                    content_hash, result_text, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(cache_key) DO UPDATE SET
                    model = excluded.model,
                    prompt_version = excluded.prompt_version,
                    prompt_name = excluded.prompt_name,
                    content_hash = excluded.content_hash,
                    result_text = excluded.result_text,
                    created_at = excluded.created_at
                """,
                (
                    key,
                    model,
                    prompt_version,
                    prompt_name,
                    content_hash,
                    result_text,
                    datetime.now(UTC).isoformat(),
                ),
            )
            connection.commit()
        finally:
            connection.close()

    def close(self) -> None:
        """Idempotent; no persistent connection (per-operation SQLite)."""
