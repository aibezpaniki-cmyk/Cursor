"""SQLite cache for LLM rewrite results keyed by sha256(prompt+content)."""

from __future__ import annotations

import hashlib
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from taipu.logger import get_logger


class RewriteCache:
    """Persist rewritten text to avoid repeat LLM calls for the same input."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.logger = get_logger()
        self._ensure()

    def _ensure(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.db_path) as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS rewrite_cache (
                    cache_key TEXT PRIMARY KEY,
                    prompt_name TEXT,
                    content_hash TEXT,
                    result_text TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            connection.commit()

    @staticmethod
    def make_key(prompt: str, content: str) -> str:
        digest = hashlib.sha256(f"{prompt}\0{content}".encode()).hexdigest()
        return digest

    def get(self, prompt: str, content: str) -> str | None:
        key = self.make_key(prompt, content)
        with sqlite3.connect(self.db_path) as connection:
            row = connection.execute(
                "SELECT result_text FROM rewrite_cache WHERE cache_key = ?",
                (key,),
            ).fetchone()
        if row is None:
            return None
        self.logger.info("RewriteCache: hit key=%s…", key[:12])
        return str(row[0])

    def set(self, prompt: str, content: str, result_text: str) -> None:
        key = self.make_key(prompt, content)
        content_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()
        with sqlite3.connect(self.db_path) as connection:
            connection.execute(
                """
                INSERT INTO rewrite_cache (
                    cache_key, prompt_name, content_hash, result_text, created_at
                ) VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(cache_key) DO UPDATE SET
                    result_text = excluded.result_text,
                    created_at = excluded.created_at
                """,
                (
                    key,
                    prompt,
                    content_hash,
                    result_text,
                    datetime.now(UTC).isoformat(),
                ),
            )
            connection.commit()
