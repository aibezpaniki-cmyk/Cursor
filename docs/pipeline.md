# Pipeline

Документация конвейера `src/pipeline/`.

## Диаграмма

```mermaid
flowchart TD
  Start([main.py]) --> Collect
  Collect --> ItemLoop{Для каждого RSSEntry}
  ItemLoop --> Normalize
  Normalize --> Rewrite
  Rewrite --> Title
  Title --> Summary
  Summary --> Validation
  Validation -->|rejected| Next[Следующий item]
  Validation -->|ok| Publish
  Publish --> Next
  Next --> ItemLoop
  ItemLoop -->|done| Report[Analytics report.json]
```

## Stages

| Stage | Модуль | Флаг |
|-------|--------|------|
| Collect | `collect.py` | всегда |
| Normalize | `normalize.py` | всегда |
| Rewrite | `rewrite.py` | `enable_rewrite` |
| Title | `title.py` | `enable_title` |
| Summary | `summary.py` | `enable_summary` |
| Validation | `validation.py` | всегда |
| Publish | `publish.py` | `enable_publish` |

Knowledge: [../knowledge/pipeline/README.md](../knowledge/pipeline/README.md)
