"""Fact memory store."""

from __future__ import annotations

import hashlib
import re
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from taipu.memory.db import MemoryDatabase


@dataclass
class FactRecord:
    id: int
    fact_hash: str
    fact: str
    source: str
    first_seen: str
    last_seen: str
    mentions: int
    confidence: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "fact_hash": self.fact_hash,
            "fact": self.fact,
            "source": self.source,
            "first_seen": self.first_seen,
            "last_seen": self.last_seen,
            "mentions": self.mentions,
            "confidence": self.confidence,
        }


_SENTENCE_RE = re.compile(r"(?<=[.!?…])\s+")


class FactMemory:
    """Extract and persist short factual statements."""

    def __init__(self, database: MemoryDatabase) -> None:
        self.database = database

    @staticmethod
    def fact_hash(text: str) -> str:
        normalized = re.sub(r"\s+", " ", (text or "").strip().casefold())
        return hashlib.sha256(normalized.encode("utf-8")).hexdigest()

    @staticmethod
    def _now() -> str:
        return datetime.now(UTC).isoformat()

    def extract_candidates(self, text: str, limit: int = 12) -> list[str]:
        sentences = [part.strip() for part in _SENTENCE_RE.split(text or "") if part.strip()]
        facts: list[str] = []
        for sentence in sentences:
            if len(sentence) < 40 or len(sentence) > 280:
                continue
            # Prefer sentences that look like claims
            if not re.search(
                r"\b(is|are|was|were|has|have|announced|launched|said|является|сообщил|заявил|представил)\b",
                sentence,
                flags=re.IGNORECASE,
            ):
                continue
            facts.append(sentence)
            if len(facts) >= limit:
                break
        return facts

    def upsert(
        self, fact: str, source: str = "", confidence: float = 0.5
    ) -> tuple[FactRecord, bool]:
        text = re.sub(r"\s+", " ", (fact or "").strip())
        if not text:
            raise ValueError("fact is required")
        digest = self.fact_hash(text)
        now = self._now()
        created = False
        with self.database.connect() as connection:
            row = connection.execute(
                "SELECT * FROM facts WHERE fact_hash = ?",
                (digest,),
            ).fetchone()
            if row is None:
                cursor = connection.execute(
                    """
                    INSERT INTO facts (
                        fact_hash, fact, source, first_seen, last_seen, mentions, confidence
                    ) VALUES (?, ?, ?, ?, ?, 1, ?)
                    """,
                    (digest, text, source or "", now, now, float(confidence)),
                )
                fact_id = int(cursor.lastrowid)
                created = True
            else:
                fact_id = int(row["id"])
                connection.execute(
                    """
                    UPDATE facts
                    SET last_seen = ?,
                        mentions = mentions + 1,
                        confidence = MAX(confidence, ?)
                    WHERE id = ?
                    """,
                    (now, float(confidence), fact_id),
                )
            record = self._get(connection, fact_id)
        assert record is not None
        return record, created

    def related_to(
        self,
        terms: list[str],
        limit: int = 8,
    ) -> list[FactRecord]:
        cleaned = [str(term).strip() for term in terms if str(term).strip()]
        if not cleaned:
            return []
        clauses = " OR ".join("fact LIKE ?" for _ in cleaned)
        params: list[Any] = [f"%{term}%" for term in cleaned]
        params.append(int(limit))
        with self.database.connect() as connection:
            rows = connection.execute(
                f"""
                SELECT * FROM facts
                WHERE {clauses}
                ORDER BY mentions DESC, confidence DESC, id DESC
                LIMIT ?
                """,
                params,
            ).fetchall()
        return [self._row_to_fact(row) for row in rows]

    def count(self) -> int:
        with self.database.connect() as connection:
            row = connection.execute("SELECT COUNT(*) AS c FROM facts").fetchone()
        return int(row["c"] if row else 0)

    @staticmethod
    def _get(connection: sqlite3.Connection, fact_id: int) -> FactRecord | None:
        row = connection.execute(
            "SELECT * FROM facts WHERE id = ?",
            (int(fact_id),),
        ).fetchone()
        return FactMemory._row_to_fact(row) if row else None

    @staticmethod
    def _row_to_fact(row: sqlite3.Row) -> FactRecord:
        return FactRecord(
            id=int(row["id"]),
            fact_hash=str(row["fact_hash"]),
            fact=str(row["fact"]),
            source=str(row["source"] or ""),
            first_seen=str(row["first_seen"]),
            last_seen=str(row["last_seen"]),
            mentions=int(row["mentions"]),
            confidence=float(row["confidence"]),
        )
