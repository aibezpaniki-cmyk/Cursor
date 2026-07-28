# Prompt Manager

Файловые промпты проекта.

## Диаграмма

```mermaid
flowchart LR
  Stage[Pipeline Stage] --> PMgr[ProviderManager]
  PMgr --> PM[PromptManager]
  PM --> Cache{Cache hit + same mtime?}
  Cache -->|yes| Render[render variables]
  Cache -->|no| Disk[Read prompts/name.txt]
  Disk --> CacheStore[Update cache]
  CacheStore --> Render
  Render --> Provider[AI Provider]
```

## Переменные

`{{text}}` `{{title}}` `{{source}}` `{{url}}` `{{date}}`

## Ошибки

`PromptNotFoundError` — файл отсутствует.

Knowledge: [../knowledge/prompts/README.md](../knowledge/prompts/README.md)
