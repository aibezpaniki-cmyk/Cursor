# ADR 0009: Long-Term Memory & Knowledge Graph

## Status

Accepted

## Context

Системе нужна долговременная память о сущностях, фактах и связях,
чтобы Rewrite опирался на прошлый контекст без дублирования новостей.

## Decision

- Пакет `src/memory/` с SQLite `data/memory.db`.
- `MemoryManager` принимает `ResearchReport` и возвращает `MemoryReport` + `MemoryContext`.
- `MemoryAgent` вставляется в цепочку: Research → Memory → Rewrite.
- `EntityResolver` объединяет псевдонимы (OpenAI / Open AI / GPT-4 …) в связанные сущности.
- Analytics получает раздел `memory`.

## Consequences

- Pipeline / ProviderManager / ParserManager публичные API не ломаются.
- Память опциональна для классического Pipeline; активна в `--agents`.
