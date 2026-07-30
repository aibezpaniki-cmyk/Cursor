"""Shared SQLite connection helpers (WAL + busy timeout)."""

from __future__ import annotations

import sqlite3
from pathlib import Path


def configure_connection(connection: sqlite3.Connection) -> sqlite3.Connection:
    """Apply journal_mode=WAL, busy_timeout, foreign_keys, synchronous=NORMAL."""
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA busy_timeout=5000")
    connection.execute("PRAGMA foreign_keys=ON")
    connection.execute("PRAGMA synchronous=NORMAL")
    return connection


def connect_sqlite(
    db_path: str | Path,
    *,
    row_factory: type[sqlite3.Row] | None = sqlite3.Row,
) -> sqlite3.Connection:
    """Open a SQLite connection with the project-wide PRAGMA defaults."""
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    configure_connection(connection)
    if row_factory is not None:
        connection.row_factory = row_factory
    return connection
