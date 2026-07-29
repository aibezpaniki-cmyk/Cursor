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

    def is_published(self, url: str) -> bool:
        """Return True if a publication with the given URL already exists."""
        if not url or not str(url).strip():
            self.logger.error("is_published failed: url is empty")
            return False

        try:
            with self._connect() as connection:
                row = connection.execute(
                    "SELECT 1 FROM publications WHERE url = ? LIMIT 1",
                    (url.strip(),),
                ).fetchone()
            return row is not None
        except sqlite3.Error as exc:
            self.logger.error("is_published failed: %s", exc)
            return False
        except Exception as exc:  # noqa: BLE001
            self.logger.exception("is_published failed unexpectedly: %s", exc)
            return False

    def add_publication(
        self,
        source: str,
        title: str,
        url: str,
        status: str,
        notes: str = "",
    ) -> bool:
        """Insert a publication row. Returns False on duplicate URL or error."""
        if not url or not str(url).strip():
            self.logger.error("add_publication failed: url is empty")
            return False

        published_at = datetime.now(UTC).isoformat()

        try:
            with self._connect() as connection:
                connection.execute(
                    """
                    INSERT INTO publications (
                        source, title, url, published_at, status, notes
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        source or "",
                        title or "",
                        url.strip(),
                        published_at,
                        status or "",
                        notes or "",
                    ),
                )
            self.logger.info("Publication added: %s", url.strip())
            return True
        except sqlite3.IntegrityError:
            self.logger.error(
                "add_publication failed: url already exists: %s",
                url.strip(),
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
                row = connection.execute(
                    "SELECT COUNT(*) AS total FROM publications"
                ).fetchone()
            return int(row["total"]) if row is not None else 0
        except sqlite3.Error as exc:
            self.logger.error("count_publications failed: %s", exc)
            return 0
        except Exception as exc:  # noqa: BLE001
            self.logger.exception("count_publications failed unexpectedly: %s", exc)
            return 0
