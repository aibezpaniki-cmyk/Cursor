"""Similarity engine for publications, topics, and duplicates."""

from __future__ import annotations

import math
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Any

from tap.logger import get_memory_logger
from tap.memory.publication_memory import PublicationMemory
from tap.memory.topic_memory import TopicMemory, TopicRecord


@dataclass
class SimilarityHit:
    url: str
    title: str
    topic: str
    score: float
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "url": self.url,
            "title": self.title,
            "topic": self.topic,
            "score": round(self.score, 4),
            "reason": self.reason,
        }


class SimilarityEngine:
    """
    Detect similar publications, recurring topics, and likely duplicates.

    Uses ``SequenceMatcher`` by default and cosine similarity when embeddings
    are available in ``embeddings``.
    """

    def __init__(
        self,
        publication_memory: PublicationMemory,
        topic_memory: TopicMemory,
        duplicate_threshold: float = 0.9,
        similar_threshold: float = 0.55,
    ) -> None:
        self.publication_memory = publication_memory
        self.topic_memory = topic_memory
        self.duplicate_threshold = float(duplicate_threshold)
        self.similar_threshold = float(similar_threshold)
        self.logger = get_memory_logger()

    def similar_publications(
        self,
        *,
        url: str,
        title: str,
        content: str,
        topic: str = "",
        limit: int = 5,
    ) -> list[SimilarityHit]:
        hits: list[SimilarityHit] = []
        query_title = title or ""
        query_body = content or ""
        query_blob = f"{query_title}\n{query_body}".strip()
        query_embedding = None  # caller may store later; we read peers' embeddings

        for record in self.publication_memory.all_publications(limit=300):
            if record.url == url:
                continue
            peer_text = self.publication_memory.get_text_snippet(record.url)
            peer_blob = f"{record.title}\n{peer_text}".strip() or record.title
            seq_score = SequenceMatcher(
                None,
                query_blob.casefold(),
                peer_blob.casefold(),
            ).ratio()
            title_score = SequenceMatcher(
                None,
                query_title.casefold(),
                (record.title or "").casefold(),
            ).ratio()
            score = max(seq_score, title_score)
            reason = "sequence"

            peer_embedding = self.publication_memory.get_embedding(record.url)
            if peer_embedding and query_embedding:
                emb_score = _cosine(query_embedding, peer_embedding)
                if emb_score > score:
                    score = emb_score
                    reason = "embedding"

            topic_boost = 0.05 if topic and record.topic == topic else 0.0
            score = min(1.0, score + topic_boost)
            if score >= self.similar_threshold:
                hits.append(
                    SimilarityHit(
                        url=record.url,
                        title=record.title,
                        topic=record.topic,
                        score=score,
                        reason=reason,
                    )
                )

        hits.sort(key=lambda item: item.score, reverse=True)
        result = hits[:limit]
        self.logger.info(
            "SimilarityEngine: similar_publications=%s for url=%s",
            len(result),
            url,
        )
        return result

    def find_duplicates(
        self,
        *,
        url: str,
        title: str,
        content: str,
    ) -> list[SimilarityHit]:
        similar = self.similar_publications(
            url=url,
            title=title,
            content=content,
            limit=20,
        )
        duplicates = [
            hit for hit in similar if hit.score >= self.duplicate_threshold
        ]
        self.logger.info(
            "SimilarityEngine: duplicates_found=%s url=%s",
            len(duplicates),
            url,
        )
        return duplicates

    def similar_topics(self, topic: str, limit: int = 5) -> list[TopicRecord]:
        return self.topic_memory.similar_topics(topic, limit=limit)


def _cosine(left: list[float], right: list[float]) -> float:
    if not left or not right or len(left) != len(right):
        return 0.0
    dot = sum(a * b for a, b in zip(left, right, strict=False))
    norm_l = math.sqrt(sum(a * a for a in left))
    norm_r = math.sqrt(sum(b * b for b in right))
    if norm_l == 0 or norm_r == 0:
        return 0.0
    return max(0.0, min(1.0, dot / (norm_l * norm_r)))
