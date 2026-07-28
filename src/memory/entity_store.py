"""Entity persistence for long-term memory."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from memory.db import MemoryDatabase


@dataclass
class EntityRecord:
    id: int
    canonical_name: str
    type: str
    description: str
    first_seen: str
    last_seen: str
    mentions: int
    confidence: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "canonical_name": self.canonical_name,
            "type": self.type,
            "description": self.description,
            "first_seen": self.first_seen,
            "last_seen": self.last_seen,
            "mentions": self.mentions,
            "confidence": self.confidence,
        }


class EntityStore:
    """CRUD helpers for ``entities`` and ``aliases`` tables."""

    def __init__(self, database: MemoryDatabase) -> None:
        self.database = database

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    def upsert(
        self,
        canonical_name: str,
        entity_type: str = "unknown",
        description: str = "",
        confidence: float = 0.5,
        aliases: list[str] | None = None,
    ) -> tuple[EntityRecord, bool]:
        """
        Insert or update an entity.

        Returns ``(record, created)``.
        """
        name = (canonical_name or "").strip()
        if not name:
            raise ValueError("canonical_name is required")
        now = self._now()
        created = False
        with self.database.connect() as connection:
            row = connection.execute(
                "SELECT * FROM entities WHERE canonical_name = ? COLLATE NOCASE",
                (name,),
            ).fetchone()
            if row is None:
                cursor = connection.execute(
                    """
                    INSERT INTO entities (
                        canonical_name, type, description,
                        first_seen, last_seen, mentions, confidence
                    ) VALUES (?, ?, ?, ?, ?, 1, ?)
                    """,
                    (
                        name,
                        entity_type or "unknown",
                        description or "",
                        now,
                        now,
                        float(confidence),
                    ),
                )
                entity_id = int(cursor.lastrowid)
                created = True
            else:
                entity_id = int(row["id"])
                connection.execute(
                    """
                    UPDATE entities
                    SET last_seen = ?,
                        mentions = mentions + 1,
                        type = CASE WHEN type = 'unknown' AND ? != 'unknown' THEN ? ELSE type END,
                        description = CASE
                            WHEN length(?) > length(description) THEN ? ELSE description
                        END,
                        confidence = MAX(confidence, ?)
                    WHERE id = ?
                    """,
                    (
                        now,
                        entity_type or "unknown",
                        entity_type or "unknown",
                        description or "",
                        description or "",
                        float(confidence),
                        entity_id,
                    ),
                )
            for alias in aliases or []:
                text = str(alias or "").strip()
                if not text:
                    continue
                connection.execute(
                    """
                    INSERT OR IGNORE INTO aliases (entity_id, alias)
                    VALUES (?, ?)
                    """,
                    (entity_id, text),
                )
            record = self._get_by_id(connection, entity_id)
        assert record is not None
        return record, created

    def resolve_alias(self, alias: str) -> EntityRecord | None:
        text = (alias or "").strip()
        if not text:
            return None
        with self.database.connect() as connection:
            row = connection.execute(
                """
                SELECT e.*
                FROM aliases a
                JOIN entities e ON e.id = a.entity_id
                WHERE a.alias = ? COLLATE NOCASE
                """,
                (text,),
            ).fetchone()
            if row:
                return self._row_to_entity(row)
            row = connection.execute(
                "SELECT * FROM entities WHERE canonical_name = ? COLLATE NOCASE",
                (text,),
            ).fetchone()
            return self._row_to_entity(row) if row else None

    def get(self, entity_id: int) -> EntityRecord | None:
        with self.database.connect() as connection:
            return self._get_by_id(connection, entity_id)

    def all_entities(self, limit: int = 500) -> list[EntityRecord]:
        with self.database.connect() as connection:
            rows = connection.execute(
                "SELECT * FROM entities ORDER BY mentions DESC, id ASC LIMIT ?",
                (int(limit),),
            ).fetchall()
        return [self._row_to_entity(row) for row in rows]

    def count(self) -> int:
        with self.database.connect() as connection:
            row = connection.execute("SELECT COUNT(*) AS c FROM entities").fetchone()
        return int(row["c"] if row else 0)

    def aliases_for(self, entity_id: int) -> list[str]:
        with self.database.connect() as connection:
            rows = connection.execute(
                "SELECT alias FROM aliases WHERE entity_id = ? ORDER BY alias",
                (int(entity_id),),
            ).fetchall()
        return [str(row["alias"]) for row in rows]

    @staticmethod
    def _get_by_id(
        connection: sqlite3.Connection,
        entity_id: int,
    ) -> EntityRecord | None:
        row = connection.execute(
            "SELECT * FROM entities WHERE id = ?",
            (int(entity_id),),
        ).fetchone()
        return EntityStore._row_to_entity(row) if row else None

    @staticmethod
    def _row_to_entity(row: sqlite3.Row) -> EntityRecord:
        return EntityRecord(
            id=int(row["id"]),
            canonical_name=str(row["canonical_name"]),
            type=str(row["type"]),
            description=str(row["description"] or ""),
            first_seen=str(row["first_seen"]),
            last_seen=str(row["last_seen"]),
            mentions=int(row["mentions"]),
            confidence=float(row["confidence"]),
        )
