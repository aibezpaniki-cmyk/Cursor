"""Publication memory store."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from typing import Any

from taipu.memory.db import MemoryDatabase


@dataclass
class PublicationMemoryRecord:
    id: int
    url: str
    title: str
    published_at: str
    quality_score: float
    provider: str
    topic: str
    entity_count: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "url": self.url,
            "title": self.title,
            "published_at": self.published_at,
            "quality_score": self.quality_score,
            "provider": self.provider,
            "topic": self.topic,
            "entity_count": self.entity_count,
        }


class PublicationMemory:
    """Persist processed publications for similarity and analytics."""

    def __init__(self, database: MemoryDatabase) -> None:
        self.database = database

    def upsert(
        self,
        url: str,
        title: str,
        published_at: str = "",
        quality_score: float = 0.0,
        provider: str = "",
        topic: str = "",
        entity_count: int = 0,
        content: str = "",
        embedding: list[float] | None = None,
    ) -> tuple[PublicationMemoryRecord, bool]:
        target = (url or "").strip()
        if not target:
            raise ValueError("url is required")
        created = False
        with self.database.connect() as connection:
            row = connection.execute(
                "SELECT * FROM publications WHERE url = ?",
                (target,),
            ).fetchone()
            if row is None:
                cursor = connection.execute(
                    """
                    INSERT INTO publications (
                        url, title, published_at, quality_score,
                        provider, topic, entity_count
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        target,
                        title or "",
                        published_at or "",
                        float(quality_score or 0.0),
                        provider or "",
                        topic or "",
                        int(entity_count or 0),
                    ),
                )
                pub_id = int(cursor.lastrowid)
                created = True
            else:
                pub_id = int(row["id"])
                connection.execute(
                    """
                    UPDATE publications
                    SET title = ?,
                        published_at = CASE WHEN ? != '' THEN ? ELSE published_at END,
                        quality_score = CASE WHEN ? > 0 THEN ? ELSE quality_score END,
                        provider = CASE WHEN ? != '' THEN ? ELSE provider END,
                        topic = CASE WHEN ? != '' THEN ? ELSE topic END,
                        entity_count = ?
                    WHERE id = ?
                    """,
                    (
                        title or "",
                        published_at or "",
                        published_at or "",
                        float(quality_score or 0.0),
                        float(quality_score or 0.0),
                        provider or "",
                        provider or "",
                        topic or "",
                        topic or "",
                        int(entity_count or 0),
                        pub_id,
                    ),
                )
            if content:
                connection.execute(
                    """
                    INSERT INTO embeddings (ref_type, ref_key, vector_json, model)
                    VALUES ('publication_text', ?, ?, ?)
                    ON CONFLICT(ref_type, ref_key) DO UPDATE SET
                        vector_json = excluded.vector_json,
                        model = excluded.model
                    """,
                    (
                        target,
                        json.dumps({"text": content[:4000]}, ensure_ascii=False),
                        "text-snippet",
                    ),
                )
            if embedding:
                connection.execute(
                    """
                    INSERT INTO embeddings (ref_type, ref_key, vector_json, model)
                    VALUES ('publication', ?, ?, ?)
                    ON CONFLICT(ref_type, ref_key) DO UPDATE SET
                        vector_json = excluded.vector_json,
                        model = excluded.model
                    """,
                    (
                        target,
                        json.dumps(list(embedding), ensure_ascii=False),
                        "manual",
                    ),
                )
            record = self._get(connection, pub_id)
        assert record is not None
        return record, created

    def all_publications(self, limit: int = 500) -> list[PublicationMemoryRecord]:
        with self.database.connect() as connection:
            rows = connection.execute(
                "SELECT * FROM publications ORDER BY id DESC LIMIT ?",
                (int(limit),),
            ).fetchall()
        return [self._row_to_pub(row) for row in rows]

    def get_text_snippet(self, url: str) -> str:
        with self.database.connect() as connection:
            row = connection.execute(
                """
                SELECT vector_json FROM embeddings
                WHERE ref_type = 'publication_text' AND ref_key = ?
                """,
                (url,),
            ).fetchone()
        if not row:
            return ""
        try:
            payload = json.loads(row["vector_json"])
        except json.JSONDecodeError:
            return ""
        if isinstance(payload, dict):
            return str(payload.get("text", "") or "")
        return ""

    def get_embedding(self, url: str) -> list[float] | None:
        with self.database.connect() as connection:
            row = connection.execute(
                """
                SELECT vector_json FROM embeddings
                WHERE ref_type = 'publication' AND ref_key = ?
                """,
                (url,),
            ).fetchone()
        if not row:
            return None
        try:
            payload = json.loads(row["vector_json"])
        except json.JSONDecodeError:
            return None
        if isinstance(payload, list) and all(isinstance(x, int | float) for x in payload):
            return [float(x) for x in payload]
        return None

    def count(self) -> int:
        with self.database.connect() as connection:
            row = connection.execute("SELECT COUNT(*) AS c FROM publications").fetchone()
        return int(row["c"] if row else 0)

    @staticmethod
    def _get(connection: sqlite3.Connection, pub_id: int) -> PublicationMemoryRecord | None:
        row = connection.execute(
            "SELECT * FROM publications WHERE id = ?",
            (int(pub_id),),
        ).fetchone()
        return PublicationMemory._row_to_pub(row) if row else None

    @staticmethod
    def _row_to_pub(row: sqlite3.Row) -> PublicationMemoryRecord:
        return PublicationMemoryRecord(
            id=int(row["id"]),
            url=str(row["url"]),
            title=str(row["title"] or ""),
            published_at=str(row["published_at"] or ""),
            quality_score=float(row["quality_score"] or 0.0),
            provider=str(row["provider"] or ""),
            topic=str(row["topic"] or ""),
            entity_count=int(row["entity_count"] or 0),
        )
