"""Topic memory store."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from typing import Any

from taipu.memory.db import MemoryDatabase


@dataclass
class TopicRecord:
    id: int
    topic: str
    parent_topic: str
    mentions: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "topic": self.topic,
            "parent_topic": self.parent_topic,
            "mentions": self.mentions,
        }


PARENT_TOPICS = {
    "AI": "Технологии",
    "Технологии": "",
    "Наука": "",
    "Политика": "",
    "Экономика": "",
    "Авто": "Технологии",
    "Здоровье": "",
    "Еда": "",
    "Путешествия": "",
    "Другое": "",
}


class TopicMemory:
    """Persist topic mention statistics and keyword links."""

    def __init__(self, database: MemoryDatabase) -> None:
        self.database = database

    def upsert_topic(self, topic: str, parent_topic: str | None = None) -> tuple[TopicRecord, bool]:
        name = (topic or "").strip() or "Другое"
        parent = parent_topic if parent_topic is not None else PARENT_TOPICS.get(name, "")
        created = False
        with self.database.connect() as connection:
            row = connection.execute(
                "SELECT * FROM topics WHERE topic = ? COLLATE NOCASE",
                (name,),
            ).fetchone()
            if row is None:
                cursor = connection.execute(
                    """
                    INSERT INTO topics (topic, parent_topic, mentions)
                    VALUES (?, ?, 1)
                    """,
                    (name, parent or ""),
                )
                topic_id = int(cursor.lastrowid)
                created = True
            else:
                topic_id = int(row["id"])
                connection.execute(
                    "UPDATE topics SET mentions = mentions + 1 WHERE id = ?",
                    (topic_id,),
                )
            record = self._get(connection, topic_id)
        assert record is not None
        return record, created

    def upsert_keywords(self, keywords: list[str], topic: str = "") -> int:
        updated = 0
        topic_name = (topic or "").strip()
        with self.database.connect() as connection:
            for keyword in keywords:
                text = str(keyword or "").strip().casefold()
                if len(text) < 3:
                    continue
                row = connection.execute(
                    """
                    SELECT id FROM keywords
                    WHERE keyword = ? COLLATE NOCASE AND topic = ?
                    """,
                    (text, topic_name),
                ).fetchone()
                if row is None:
                    connection.execute(
                        """
                        INSERT INTO keywords (keyword, topic, mentions)
                        VALUES (?, ?, 1)
                        """,
                        (text, topic_name),
                    )
                else:
                    connection.execute(
                        "UPDATE keywords SET mentions = mentions + 1 WHERE id = ?",
                        (int(row["id"]),),
                    )
                updated += 1
        return updated

    def similar_topics(self, topic: str, limit: int = 5) -> list[TopicRecord]:
        name = (topic or "").strip()
        with self.database.connect() as connection:
            rows = connection.execute(
                """
                SELECT * FROM topics
                WHERE topic != ? COLLATE NOCASE
                ORDER BY
                    CASE WHEN parent_topic = (
                        SELECT parent_topic FROM topics WHERE topic = ? COLLATE NOCASE
                    ) THEN 0 ELSE 1 END,
                    mentions DESC
                LIMIT ?
                """,
                (name, name, int(limit)),
            ).fetchall()
        return [self._row_to_topic(row) for row in rows]

    def count(self) -> int:
        with self.database.connect() as connection:
            row = connection.execute("SELECT COUNT(*) AS c FROM topics").fetchone()
        return int(row["c"] if row else 0)

    @staticmethod
    def _get(connection: sqlite3.Connection, topic_id: int) -> TopicRecord | None:
        row = connection.execute(
            "SELECT * FROM topics WHERE id = ?",
            (int(topic_id),),
        ).fetchone()
        return TopicMemory._row_to_topic(row) if row else None

    @staticmethod
    def _row_to_topic(row: sqlite3.Row) -> TopicRecord:
        return TopicRecord(
            id=int(row["id"]),
            topic=str(row["topic"]),
            parent_topic=str(row["parent_topic"] or ""),
            mentions=int(row["mentions"]),
        )
