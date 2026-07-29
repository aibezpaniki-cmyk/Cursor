"""SQLite storage for publication history."""

from __future__ import annotations

import sqlite3
from collections.abc import Generator, Iterable
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from taipu.logger import get_logger
from taipu.paths import resolve_project_root
from taipu.utils.urls import normalize_url

# Statuses that always block a new publish attempt for the same URL.
_ALWAYS_BLOCKING = frozenset({"published", "success", "failed_permanent"})
_IN_FLIGHT = "in_flight"
_FAILED_PERMANENT = "failed_permanent"


class Database:
    """Persist and query publication records in a local SQLite database."""

    DEFAULT_DB_NAME = "publisher.db"
    DEFAULT_IN_FLIGHT_TTL_MINUTES = 30

    def __init__(
        self,
        db_path: str | Path | None = None,
        *,
        in_flight_ttl_minutes: int = DEFAULT_IN_FLIGHT_TTL_MINUTES,
    ) -> None:
        if db_path is None:
            db_path = resolve_project_root() / "data" / self.DEFAULT_DB_NAME

        self.db_path = Path(db_path)
        self.in_flight_ttl_minutes = max(
            1, int(in_flight_ttl_minutes or self.DEFAULT_IN_FLIGHT_TTL_MINUTES)
        )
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
                        notes TEXT,
                        message_id INTEGER,
                        chat_id TEXT
                    )
                    """
                )
                self._migrate_publications(connection)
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

    @staticmethod
    def _migrate_publications(connection: sqlite3.Connection) -> None:
        """Add message_id / chat_id columns on existing databases."""
        columns = {
            str(row[1]) for row in connection.execute("PRAGMA table_info(publications)").fetchall()
        }
        if "message_id" not in columns:
            connection.execute("ALTER TABLE publications ADD COLUMN message_id INTEGER")
        if "chat_id" not in columns:
            connection.execute("ALTER TABLE publications ADD COLUMN chat_id TEXT")

    def _normalized(self, url: str) -> str:
        return normalize_url(url) or str(url or "").strip()

    def _stale_cutoff(self, now: datetime | None = None) -> str:
        moment = now if now is not None else datetime.now(UTC)
        return (moment - timedelta(minutes=self.in_flight_ttl_minutes)).isoformat()

    def _is_stale_in_flight(
        self, status: str, published_at: str, *, now: datetime | None = None
    ) -> bool:
        if status != _IN_FLIGHT:
            return False
        stamp = str(published_at or "").strip()
        if not stamp:
            return True
        try:
            parsed = datetime.fromisoformat(stamp)
        except ValueError:
            return True
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=UTC)
        moment = now if now is not None else datetime.now(UTC)
        age = moment - parsed.astimezone(UTC)
        return age >= timedelta(minutes=self.in_flight_ttl_minutes)

    def is_published(self, url: str) -> bool:
        """
        Return True if the URL is already published or freshly in-flight.

        Stale ``in_flight`` rows (older than ``in_flight_ttl_minutes``) do not
        block. Fail-closed: SQLite errors are re-raised.
        """
        if not url or not str(url).strip():
            self.logger.error("is_published failed: url is empty")
            return False

        key = self._normalized(url)
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT status, published_at FROM publications
                WHERE url = ?
                LIMIT 1
                """,
                (key,),
            ).fetchone()
        if row is None:
            return False
        status = str(row["status"] or "").strip().lower()
        if status in _ALWAYS_BLOCKING:
            return True
        if status == _IN_FLIGHT:
            return not self._is_stale_in_flight(status, str(row["published_at"] or ""))
        return False

    def begin_publication(
        self,
        source: str,
        title: str,
        url: str,
        notes: str = "",
    ) -> bool:
        """
        Atomically claim a URL with status ``in_flight`` before sending.

        Uses ``INSERT ... ON CONFLICT DO UPDATE`` so concurrent claimants cannot
        both succeed. Fresh ``in_flight`` / ``published`` / ``failed_permanent``
        rows block; stale ``in_flight`` (past TTL) and retryable ``failed`` rows
        are reclaimed with a WARNING.
        """
        if not url or not str(url).strip():
            self.logger.error("begin_publication failed: url is empty")
            return False

        key = self._normalized(url)
        now = datetime.now(UTC)
        published_at = now.isoformat()
        cutoff = self._stale_cutoff(now)
        claim_notes = notes or "in_flight"

        with self._connect() as connection:
            # Inspect existing row for stale reclaim logging (best-effort).
            existing = connection.execute(
                "SELECT status, published_at, notes FROM publications WHERE url = ? LIMIT 1",
                (key,),
            ).fetchone()
            stale_reclaim = False
            if existing is not None:
                prev_status = str(existing["status"] or "").strip().lower()
                if self._is_stale_in_flight(
                    prev_status, str(existing["published_at"] or ""), now=now
                ):
                    stale_reclaim = True
                    claim_notes = (
                        f"reclaimed_stale_in_flight ttl_min={self.in_flight_ttl_minutes}; "
                        f"prev_notes={existing['notes'] or ''}"
                    )[:500]

            cursor = connection.execute(
                """
                INSERT INTO publications (
                    source, title, url, published_at, status, notes
                ) VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(url) DO UPDATE SET
                    source = excluded.source,
                    title = excluded.title,
                    published_at = excluded.published_at,
                    status = excluded.status,
                    notes = excluded.notes
                WHERE
                    publications.status NOT IN ('published', 'success', 'failed_permanent')
                    AND (
                        publications.status != 'in_flight'
                        OR publications.published_at IS NULL
                        OR publications.published_at = ''
                        OR publications.published_at < ?
                    )
                """,
                (
                    source or "",
                    title or "",
                    key,
                    published_at,
                    _IN_FLIGHT,
                    claim_notes,
                    cutoff,
                ),
            )
            claimed = cursor.rowcount > 0

        if not claimed:
            self.logger.warning("begin_publication: url already claimed/published: %s", key)
            return False

        if stale_reclaim:
            self.logger.warning(
                "begin_publication: reclaimed stale in_flight url=%s ttl_min=%s",
                key,
                self.in_flight_ttl_minutes,
            )
        else:
            self.logger.info("Publication in_flight: %s", key)
        return True

    def finalize_publication(
        self,
        url: str,
        status: str,
        notes: str = "",
        *,
        message_id: int | None = None,
        chat_id: str | None = None,
    ) -> bool:
        """Update an existing row to ``published`` or ``failed``."""
        if not url or not str(url).strip():
            self.logger.error("finalize_publication failed: url is empty")
            return False

        key = self._normalized(url)
        final = (status or "").strip().lower() or "failed"
        if final == "success":
            final = "published"
        if final in {"permanent", "failed_perm"}:
            final = _FAILED_PERMANENT

        with self._connect() as connection:
            cursor = connection.execute(
                """
                UPDATE publications
                SET status = ?, notes = ?, published_at = ?,
                    message_id = COALESCE(?, message_id),
                    chat_id = COALESCE(?, chat_id)
                WHERE url = ?
                """,
                (
                    final,
                    notes or "",
                    datetime.now(UTC).isoformat(),
                    message_id,
                    chat_id,
                    key,
                ),
            )
            if cursor.rowcount <= 0:
                self.logger.error("finalize_publication: no row for url=%s", key)
                return False
        self.logger.info(
            "Publication %s: %s (message_id=%s)",
            final,
            key,
            message_id,
        )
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

        Intentionally fail-open: SQLite errors are logged and return ``False``
        (unlike ``is_published``, which is fail-closed). Prefer
        ``begin_publication`` / ``finalize_publication`` on the publish path.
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
                    SELECT id, source, title, url, published_at, status, notes,
                           message_id, chat_id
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
