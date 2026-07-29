"""Relation persistence for the knowledge graph."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from typing import Any

from taipu.memory.db import MemoryDatabase


@dataclass
class RelationRecord:
    id: int
    source_entity: int
    relation: str
    target_entity: int
    confidence: float
    source_name: str = ""
    target_name: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "source_entity": self.source_entity,
            "relation": self.relation,
            "target_entity": self.target_entity,
            "confidence": self.confidence,
            "source": self.source_name,
            "target": self.target_name,
        }


class RelationStore:
    """CRUD for ``relations`` edges."""

    def __init__(self, database: MemoryDatabase) -> None:
        self.database = database

    def upsert(
        self,
        source_entity: int,
        relation: str,
        target_entity: int,
        confidence: float = 0.5,
    ) -> tuple[RelationRecord, bool]:
        rel = (relation or "").strip()
        if not rel:
            raise ValueError("relation is required")
        if int(source_entity) == int(target_entity):
            raise ValueError("source and target must differ")
        created = False
        with self.database.connect() as connection:
            row = connection.execute(
                """
                SELECT * FROM relations
                WHERE source_entity = ? AND relation = ? AND target_entity = ?
                """,
                (int(source_entity), rel, int(target_entity)),
            ).fetchone()
            if row is None:
                cursor = connection.execute(
                    """
                    INSERT INTO relations (source_entity, relation, target_entity, confidence)
                    VALUES (?, ?, ?, ?)
                    """,
                    (int(source_entity), rel, int(target_entity), float(confidence)),
                )
                rel_id = int(cursor.lastrowid)
                created = True
            else:
                rel_id = int(row["id"])
                connection.execute(
                    """
                    UPDATE relations
                    SET confidence = MAX(confidence, ?)
                    WHERE id = ?
                    """,
                    (float(confidence), rel_id),
                )
            record = self._get(connection, rel_id)
        assert record is not None
        return record, created

    def for_entities(self, entity_ids: list[int], limit: int = 50) -> list[RelationRecord]:
        if not entity_ids:
            return []
        placeholders = ",".join("?" for _ in entity_ids)
        params = list(entity_ids) + list(entity_ids) + [int(limit)]
        with self.database.connect() as connection:
            rows = connection.execute(
                f"""
                SELECT r.*,
                       s.canonical_name AS source_name,
                       t.canonical_name AS target_name
                FROM relations r
                JOIN entities s ON s.id = r.source_entity
                JOIN entities t ON t.id = r.target_entity
                WHERE r.source_entity IN ({placeholders})
                   OR r.target_entity IN ({placeholders})
                ORDER BY r.confidence DESC, r.id DESC
                LIMIT ?
                """,
                params,
            ).fetchall()
        return [self._row_to_relation(row) for row in rows]

    def count(self) -> int:
        with self.database.connect() as connection:
            row = connection.execute("SELECT COUNT(*) AS c FROM relations").fetchone()
        return int(row["c"] if row else 0)

    def all_relations(self, limit: int = 200) -> list[RelationRecord]:
        with self.database.connect() as connection:
            rows = connection.execute(
                """
                SELECT r.*,
                       s.canonical_name AS source_name,
                       t.canonical_name AS target_name
                FROM relations r
                JOIN entities s ON s.id = r.source_entity
                JOIN entities t ON t.id = r.target_entity
                ORDER BY r.id DESC
                LIMIT ?
                """,
                (int(limit),),
            ).fetchall()
        return [self._row_to_relation(row) for row in rows]

    @staticmethod
    def _get(connection: sqlite3.Connection, rel_id: int) -> RelationRecord | None:
        row = connection.execute(
            """
            SELECT r.*,
                   s.canonical_name AS source_name,
                   t.canonical_name AS target_name
            FROM relations r
            JOIN entities s ON s.id = r.source_entity
            JOIN entities t ON t.id = r.target_entity
            WHERE r.id = ?
            """,
            (int(rel_id),),
        ).fetchone()
        return RelationStore._row_to_relation(row) if row else None

    @staticmethod
    def _row_to_relation(row: sqlite3.Row) -> RelationRecord:
        return RelationRecord(
            id=int(row["id"]),
            source_entity=int(row["source_entity"]),
            relation=str(row["relation"]),
            target_entity=int(row["target_entity"]),
            confidence=float(row["confidence"]),
            source_name=str(row["source_name"] if "source_name" in row.keys() else ""),
            target_name=str(row["target_name"] if "target_name" in row.keys() else ""),
        )
