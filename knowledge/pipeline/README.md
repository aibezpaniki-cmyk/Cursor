# Pipeline

Конвейер `src/pipeline/` обрабатывает RSS по шагам.

## Этапы

1. Collect
2. Normalize
3. Rewrite (`enable_rewrite`)
4. Title (`enable_title`)
5. Summary (`enable_summary`)
6. Validation
7. Publish (`enable_publish`)

## Схема

```mermaid
flowchart LR
  C[Collect] --> N[Normalize]
  N --> R[Rewrite]
  R --> T[Title]
  T --> S[Summary]
  S --> V[Validation]
  V --> P[Publish]
```

Ошибка одного RSS-элемента не останавливает остальные.

Документ: [../../docs/pipeline.md](../../docs/pipeline.md)  
Пример stage: [../examples/new_pipeline_stage.md](../examples/new_pipeline_stage.md)
