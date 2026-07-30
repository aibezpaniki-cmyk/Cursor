# Memory System

Долговременная память проекта: сущности, факты, связи, похожие публикации.

## SQLite

Файл: `data/memory.db`

Таблицы: `entities`, `aliases`, `relations`, `facts`, `topics`, `publications`, `keywords`, `embeddings`.

## MemoryManager

Принимает `ResearchReport`, обновляет память и Knowledge Graph, ищет похожие публикации/темы.

## Agent flow

```text
Research → MemoryAgent → Rewrite
```

`RewriteAgent` получает:

- ResearchReport
- MemoryContext
- SimilarPublications
- RelatedFacts
- KnowledgeGraphContext

## MemoryReport

```json
{
  "entities_updated": 18,
  "new_entities": 4,
  "relations_created": 11,
  "facts_added": 7,
  "duplicates_found": 2,
  "similar_publications": 5
}
```

Лог: `logs/memory.log`
