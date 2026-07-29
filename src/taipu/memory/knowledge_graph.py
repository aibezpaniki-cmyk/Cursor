"""Knowledge graph helpers over entities and relations."""

from __future__ import annotations

import re
from collections.abc import Iterable

from taipu.logger import get_memory_logger
from taipu.memory.entity_store import EntityRecord, EntityStore
from taipu.memory.relation_store import RelationRecord, RelationStore

KNOWN_RELATIONS: tuple[tuple[str, str, str, float], ...] = (
    ("OpenAI", "produces", "ChatGPT", 0.95),
    ("OpenAI", "produces", "GPT", 0.9),
    ("OpenAI", "produces", "GPT-4", 0.92),
    ("OpenAI", "produces", "GPT-5", 0.92),
    ("Google", "produces", "Gemini", 0.9),
    ("Anthropic", "produces", "Claude", 0.9),
    ("Meta", "produces", "Llama", 0.85),
    ("Microsoft", "produces", "Copilot", 0.85),
    ("Microsoft", "partners_with", "OpenAI", 0.85),
)

_PATTERN_RELATIONS: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(
            r"(?P<source>[A-ZА-ЯЁ][\w.-]{1,40})\s+(?:CEO|CTO|founder|основатель|гендиректор)\s+(?:of|of the|компании)?\s*(?P<target>[A-ZА-ЯЁ][\w.-]{1,40})",
            re.IGNORECASE,
        ),
        "leads",
    ),
    (
        re.compile(
            r"(?P<source>[A-ZА-ЯЁ][\w.-]{1,40})\s+(?:launched|released|announced|представил|выпустил)\s+(?P<target>[A-ZА-ЯЁ][\w.-]{1,60})",
            re.IGNORECASE,
        ),
        "produces",
    ),
    (
        re.compile(
            r"(?P<source>[A-ZА-ЯЁ][\w.-]{1,40})\s+(?:based in|headquartered in|из|в)\s+(?P<target>[A-ZА-ЯЁ][\w.-]{1,40})",
            re.IGNORECASE,
        ),
        "located_in",
    ),
)


class KnowledgeGraph:
    """
    Store and query entity relations.

    Examples:
    Company → Product, Company → Leader, Country → Company,
    Person → Company, Technology → Company.
    """

    def __init__(
        self,
        entity_store: EntityStore,
        relation_store: RelationStore,
    ) -> None:
        self.entity_store = entity_store
        self.relation_store = relation_store
        self.logger = get_memory_logger()

    def update_from_entities(
        self,
        entities: Iterable[EntityRecord],
        text: str = "",
    ) -> list[RelationRecord]:
        """Infer and upsert relations for the current entity set / text."""
        created: list[RelationRecord] = []
        entity_list = list(entities)
        by_name = {item.canonical_name.casefold(): item for item in entity_list}

        # Known catalog relations when at least one endpoint was just seen.
        seen_ids = {e.id for e in entity_list}
        for source_name, relation, target_name, confidence in KNOWN_RELATIONS:
            source = self.entity_store.resolve_alias(source_name)
            target = self.entity_store.resolve_alias(target_name)
            if source is None and source_name.casefold() in by_name:
                source = by_name[source_name.casefold()]
            if target is None and target_name.casefold() in by_name:
                target = by_name[target_name.casefold()]

            touched = False
            if source is not None and source.id in seen_ids:
                touched = True
            if target is not None and target.id in seen_ids:
                touched = True
            if not touched:
                continue

            if source is None:
                source, _ = self.entity_store.upsert(source_name, entity_type="company")
            if target is None:
                target, _ = self.entity_store.upsert(target_name, entity_type="product")

            record, was_created = self.relation_store.upsert(
                source_entity=source.id,
                relation=relation,
                target_entity=target.id,
                confidence=confidence,
            )
            if was_created:
                created.append(record)

        # Pattern-based relations from raw text.
        for pattern, relation in _PATTERN_RELATIONS:
            for match in pattern.finditer(text or ""):
                source_raw = match.group("source")
                target_raw = match.group("target")
                source = self.entity_store.resolve_alias(source_raw)
                target = self.entity_store.resolve_alias(target_raw)
                if source is None:
                    source, _ = self.entity_store.upsert(source_raw, entity_type="unknown")
                if target is None:
                    target, _ = self.entity_store.upsert(target_raw, entity_type="unknown")
                record, was_created = self.relation_store.upsert(
                    source_entity=source.id,
                    relation=relation,
                    target_entity=target.id,
                    confidence=0.6,
                )
                if was_created:
                    created.append(record)

        # Co-occurrence edges for company ↔ technology / product.
        companies = [e for e in entity_list if e.type in {"company"}]
        products = [e for e in entity_list if e.type in {"product", "technology", "keyword"}]
        for company in companies:
            for product in products[:6]:
                if company.id == product.id:
                    continue
                relation = "produces" if product.type == "product" else "uses"
                record, was_created = self.relation_store.upsert(
                    source_entity=company.id,
                    relation=relation,
                    target_entity=product.id,
                    confidence=0.45,
                )
                if was_created:
                    created.append(record)

        self.logger.info("KnowledgeGraph: relations_created=%s", len(created))
        return created

    def context_for(self, entities: Iterable[EntityRecord], limit: int = 20) -> list[dict]:
        ids = [item.id for item in entities]
        relations = self.relation_store.for_entities(ids, limit=limit)
        return [item.to_dict() for item in relations]

    def stats(self) -> dict[str, int]:
        return {
            "entities": self.entity_store.count(),
            "relations": self.relation_store.count(),
        }
