"""EntityResolver — normalize aliases into canonical entities."""

from __future__ import annotations

import re
from dataclasses import dataclass

from taipu.logger import get_memory_logger
from taipu.memory.entity_store import EntityRecord, EntityStore


@dataclass(frozen=True)
class AliasGroup:
    canonical_name: str
    entity_type: str
    aliases: tuple[str, ...]
    description: str = ""


DEFAULT_ALIAS_GROUPS: tuple[AliasGroup, ...] = (
    AliasGroup(
        "OpenAI",
        "company",
        ("OpenAI", "Open AI"),
        "AI research and product company",
    ),
    AliasGroup(
        "ChatGPT",
        "product",
        ("ChatGPT", "Chat GPT"),
        "OpenAI conversational product",
    ),
    AliasGroup(
        "GPT",
        "technology",
        ("GPT",),
        "Generative Pre-trained Transformer family",
    ),
    AliasGroup(
        "GPT-4",
        "product",
        ("GPT-4", "GPT4", "GPT-4o"),
        "OpenAI GPT-4 model family",
    ),
    AliasGroup(
        "GPT-5",
        "product",
        ("GPT-5", "GPT5"),
        "OpenAI GPT-5 model family",
    ),
    AliasGroup(
        "Google",
        "company",
        ("Google", "Alphabet"),
        "Technology company",
    ),
    AliasGroup(
        "Gemini",
        "product",
        ("Gemini", "Google Gemini", "Bard"),
        "Google AI product",
    ),
    AliasGroup(
        "Microsoft",
        "company",
        ("Microsoft", "MSFT"),
        "Technology company",
    ),
    AliasGroup(
        "Copilot",
        "product",
        ("Copilot", "Microsoft Copilot", "Bing Chat"),
        "Microsoft AI assistant",
    ),
    AliasGroup(
        "Anthropic",
        "company",
        ("Anthropic",),
        "AI safety company",
    ),
    AliasGroup(
        "Claude",
        "product",
        ("Claude", "Claude 3", "Claude 3.5", "Claude 4"),
        "Anthropic AI assistant",
    ),
    AliasGroup(
        "Meta",
        "company",
        ("Meta", "Facebook"),
        "Technology company",
    ),
    AliasGroup(
        "Llama",
        "product",
        ("Llama", "LLaMA", "Llama 3"),
        "Meta open LLM family",
    ),
    AliasGroup(
        "Apple",
        "company",
        ("Apple", "Apple Inc"),
        "Technology company",
    ),
    AliasGroup(
        "NVIDIA",
        "company",
        ("NVIDIA", "Nvidia", "NVDA"),
        "GPU and AI hardware company",
    ),
    AliasGroup(
        "Telegram",
        "product",
        ("Telegram", "Telegram Bot API", "TG"),
        "Messaging platform",
    ),
)

_MULTIWORD_RE = re.compile(r"\b([A-ZА-ЯЁ][\wА-Яа-яЁё+-]*(?:\s+[A-ZА-ЯЁ][\wА-Яа-яЁё+-]*){1,3})\b")
_TECH_TOKEN_RE = re.compile(
    r"\b(AI|LLM|GPT-\d+|ChatGPT|OpenAI|DeepSeek|Qwen|Mistral|Claude)\b",
    re.IGNORECASE,
)


class EntityResolver:
    """
    Resolve surface forms into canonical entities.

    Merges known aliases such as OpenAI / Open AI / ChatGPT / GPT / GPT-4 / GPT-5.
    """

    def __init__(
        self,
        entity_store: EntityStore,
        alias_groups: tuple[AliasGroup, ...] | None = None,
    ) -> None:
        self.entity_store = entity_store
        self.alias_groups = alias_groups or DEFAULT_ALIAS_GROUPS
        self.logger = get_memory_logger()
        self._alias_index = self._build_index(self.alias_groups)

    @staticmethod
    def _build_index(groups: tuple[AliasGroup, ...]) -> dict[str, AliasGroup]:
        index: dict[str, AliasGroup] = {}
        for group in groups:
            for alias in group.aliases:
                index[alias.casefold()] = group
            index[group.canonical_name.casefold()] = group
        return index

    def seed_aliases(self) -> int:
        """Ensure default alias dictionary exists in SQLite."""
        created = 0
        for group in self.alias_groups:
            _, was_created = self.entity_store.upsert(
                canonical_name=group.canonical_name,
                entity_type=group.entity_type,
                description=group.description,
                confidence=0.95,
                aliases=list(group.aliases),
            )
            if was_created:
                created += 1
        self.logger.info(
            "EntityResolver: seeded alias groups=%s new=%s", len(self.alias_groups), created
        )
        return created

    def canonical_name_for(self, text: str) -> str:
        key = (text or "").strip().casefold()
        group = self._alias_index.get(key)
        if group:
            return group.canonical_name
        entity = self.entity_store.resolve_alias(text)
        if entity:
            return entity.canonical_name
        return (text or "").strip()

    def resolve_mentions(self, text: str, keywords: list[str] | None = None) -> list[EntityRecord]:
        """Find and upsert entities mentioned in text / keywords."""
        blob = text or ""
        candidates: list[tuple[str, str, float]] = []

        for group in self.alias_groups:
            for alias in group.aliases:
                if re.search(rf"\b{re.escape(alias)}\b", blob, flags=re.IGNORECASE):
                    candidates.append((group.canonical_name, group.entity_type, 0.9))
                    break

        for match in _TECH_TOKEN_RE.finditer(blob):
            token = match.group(1)
            canonical = self.canonical_name_for(token)
            group = self._alias_index.get(canonical.casefold())
            entity_type = group.entity_type if group else "technology"
            candidates.append((canonical, entity_type, 0.75))

        for match in _MULTIWORD_RE.finditer(blob):
            phrase = match.group(1).strip()
            if len(phrase) < 4:
                continue
            if phrase.casefold() in {"the", "this", "that"}:
                continue
            canonical = self.canonical_name_for(phrase)
            group = self._alias_index.get(canonical.casefold())
            entity_type = group.entity_type if group else "unknown"
            candidates.append((canonical, entity_type, 0.55))

        for keyword in keywords or []:
            word = str(keyword or "").strip()
            if len(word) < 3:
                continue
            canonical = self.canonical_name_for(word)
            group = self._alias_index.get(canonical.casefold())
            entity_type = group.entity_type if group else "keyword"
            candidates.append((canonical, entity_type, 0.5))

        # de-dupe by canonical name
        best: dict[str, tuple[str, float]] = {}
        for name, entity_type, confidence in candidates:
            key = name.casefold()
            if key not in best or confidence > best[key][1]:
                best[key] = (entity_type, confidence)

        records: list[EntityRecord] = []
        for name_key, (entity_type, confidence) in best.items():
            # recover original casing from candidates
            display = next(
                (n for n, _, _ in candidates if n.casefold() == name_key),
                name_key,
            )
            aliases = []
            group = self._alias_index.get(name_key)
            if group:
                display = group.canonical_name
                aliases = list(group.aliases)
            record, _ = self.entity_store.upsert(
                canonical_name=display,
                entity_type=entity_type,
                confidence=confidence,
                aliases=aliases,
            )
            records.append(record)
        self.logger.info("EntityResolver: resolved %s entities", len(records))
        return records
