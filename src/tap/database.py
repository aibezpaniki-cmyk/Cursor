"""SQLite storage for publication history."""

from __future__ import annotations

import sqlite3
from collections.abc import Generator, Iterable
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from tap.logger import get_logger
from tap.paths import PROJECT_ROOT
from tap.utils.urls import normalize_url

# Statuses that block a new publish attempt for the same URL.
_BLOCKING_STATUSES = frozenset({"published", "success", "in_flight"})


class Database:
    """Persist and query publication records in a local SQLite database."""

    DEFAULT_DB_NAME = "publisher.db"

    def __init__(self, db_path: str | Path | None = None) -> None:
        if db_path is None:
            db_path = PROJECT_ROOT / "data" / self.DEFAULT_DB_NAME

        self.db_path = Path(db_path)
        self.logger = get_logger()

    @contextmanager
    def _connect(self) -> Generator[sqlite3.Connection, None, None]:
        """Open a SQLite connection with row access by column name."""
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
        """Create the database file and ``publications`` table if needed."""
        try:
            with self._connect() as connection:
                connection.execute(
                    """
                    CREATE TABLE IF NOT EXISTS publications (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        source TEXT,
                        title TEXT,
                        url TEXT UNIQUE,
                        published_at TEXT,
                        status TEXT,
                        notes TEXT
                    )
                    """
                )
            self.logger.info("Database ready: %s", self.db_path)
            return True
        except sqlite3.Error as exc:
            self.logger.error("Database initialize failed: %s", exc)
            return False
        except OSError as exc:
            self.logger.error(
                "Database initialize failed: cannot access %s (%s)",
                self.db_path,
                exc,
            )
            return False
        except Exception as exc:  # noqa: BLE001
            self.logger.exception("Database initialize failed unexpectedly: %s", exc)
            return False

    def _normalized(self, url: str) -> str:
        return normalize_url(url) or str(url or "").strip()

    def is_published(self, url: str) -> bool:
        """
        Return True if the URL is already published, in-flight, or legacy success.

        Fail-closed: SQLite errors are re-raised so the pipeline skips the item
        instead of treating a DB outage as «never published».
        """
        if not url or not str(url).strip():
            self.logger.error("is_published failed: url is empty")
            return False

        key = self._normalized(url)
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT status FROM publications
                WHERE url = ?
                LIMIT 1
                """,
                (key,),
            ).fetchone()
        if row is None:
            return False
        status = str(row["status"] or "").strip().lower()
        return status in _BLOCKING_STATUSES

    def begin_publication(
        self,
        source: str,
        title: str,
        url: str,
        notes: str = "",
    ) -> bool:
        """
        Claim a URL with status ``in_flight`` before sending.

        Returns True when the claim succeeds. Returns False when a blocking
        row already exists (published / in_flight / legacy success).
        Re-raises ``sqlite3.Error`` (fail-closed).
        """
        if not url or not str(url).strip():
            self.logger.error("begin_publication failed: url is empty")
            return False

        key = self._normalized(url)
        published_at = datetime.now(UTC).isoformat()

        with self._connect() as connection:
            existing = connection.execute(
                "SELECT id, status FROM publications WHERE url = ? LIMIT 1",
                (key,),
            ).fetchone()
            if existing is not None:
                status = str(existing["status"] or "").strip().lower()
                if status in _BLOCKING_STATUSES:
                    self.logger.warning(
                        "begin_publication: url already %s: %s",
                        status,
                        key,
                    )
                    return False
                # failed (or other non-blocking) → reclaim for retry
                connection.execute(
                    """
                    UPDATE publications
                    SET source = ?, title = ?, published_at = ?, status = ?, notes = ?
                    WHERE url = ?
                    """,
                    (
                        source or "",
                        title or "",
                        published_at,
                        "in_flight",
                        notes or "",
                        key,
                    ),
                )
                self.logger.info("Publication reclaimed in_flight: %s", key)
                return True

            connection.execute(
                """
                INSERT INTO publications (
                    source, title, url, published_at, status, notes
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    source or "",
                    title or "",
                    key,
                    published_at,
                    "in_flight",
                    notes or "",
                ),
            )
        self.logger.info("Publication in_flight: %s", key)
        return True

    def finalize_publication(
        self,
        url: str,
        status: str,
        notes: str = "",
    ) -> bool:
        """Update an existing row to ``published`` or ``failed``."""
        if not url or not str(url).strip():
            self.logger.error("finalize_publication failed: url is empty")
            return False

        key = self._normalized(url)
        final = (status or "").strip().lower() or "failed"
        if final == "success":
            final = "published"

        with self._connect() as connection:
            cursor = connection.execute(
                """
                UPDATE publications
                SET status = ?, notes = ?, published_at = ?
                WHERE url = ?
                """,
                (final, notes or "", datetime.now(UTC).isoformat(), key),
            )
            if cursor.rowcount <= 0:
                self.logger.error("finalize_publication: no row for url=%s", key)
                return False
        self.logger.info("Publication %s: %s", final, key)
        return True

    def add_publication(
        self,
        source: str,
        title: str,
        url: str,
        status: str,
        notes: str = "",
    ) -> bool:
        """
        Insert or upsert a publication row.

        Prefer ``begin_publication`` / ``finalize_publication`` for the
        publish path. This method remains for callers that record a final
        status in one step (uses normalized URL).
        """
        if not url or not str(url).strip():
            self.logger.error("add_publication failed: url is empty")
            return False

        key = self._normalized(url)
        published_at = datetime.now(UTC).isoformat()
        final = (status or "").strip()
        if final.lower() == "success":
            final = "published"

        try:
            with self._connect() as connection:
                existing = connection.execute(
                    "SELECT id FROM publications WHERE url = ? LIMIT 1",
                    (key,),
                ).fetchone()
                if existing is not None:
                    connection.execute(
                        """
                        UPDATE publications
                        SET source = ?, title = ?, published_at = ?, status = ?, notes = ?
                        WHERE url = ?
                        """,
                        (
                            source or "",
                            title or "",
                            published_at,
                            final,
                            notes or "",
                            key,
                        ),
                    )
                else:
                    connection.execute(
                        """
                        INSERT INTO publications (
                            source, title, url, published_at, status, notes
                        ) VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (
                            source or "",
                            title or "",
                            key,
                            published_at,
                            final,
                            notes or "",
                        ),
                    )
            self.logger.info("Publication added: %s", key)
            return True
        except sqlite3.IntegrityError:
            self.logger.error(
                "add_publication failed: url already exists: %s",
                key,
            )
            return False
        except sqlite3.Error as exc:
            self.logger.error("add_publication failed: %s", exc)
            return False
        except Exception as exc:  # noqa: BLE001
            self.logger.exception("add_publication failed unexpectedly: %s", exc)
            return False

    def get_last_publications(self, limit: int = 20) -> list[dict[str, Any]]:
        """Return the newest publications as dictionaries."""
        try:
            safe_limit = max(0, int(limit))
            with self._connect() as connection:
                rows: Iterable[sqlite3.Row] = connection.execute(
                    """
                    SELECT id, source, title, url, published_at, status, notes
                    FROM publications
                    ORDER BY id DESC
                    LIMIT ?
                    """,
                    (safe_limit,),
                ).fetchall()
            return [dict(row) for row in rows]
        except (TypeError, ValueError) as exc:
            self.logger.error("get_last_publications failed: invalid limit (%s)", exc)
            return []
        except sqlite3.Error as exc:
            self.logger.error("get_last_publications failed: %s", exc)
            return []
        except Exception as exc:  # noqa: BLE001
            self.logger.exception(
                "get_last_publications failed unexpectedly: %s",
                exc,
            )
            return []

    def count_publications(self) -> int:
        """Return the total number of stored publications."""
        try:
            with self._connect() as connection:
                row = connection.execute("SELECT COUNT(*) AS total FROM publications").fetchone()
            return int(row["total"]) if row is not None else 0
        except sqlite3.Error as exc:
            self.logger.error("count_publications failed: %s", exc)
            return 0
        except Exception as exc:  # noqa: BLE001
            self.logger.exception("count_publications failed unexpectedly: %s", exc)
            return 0
