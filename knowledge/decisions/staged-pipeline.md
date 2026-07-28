# Decision: Staged pipeline

## Status

Accepted

## Context

Обработка контента включает много шагов с разными флагами включения.

## Decision

Каждый шаг — `PipelineStage`. Оркестрация — `PipelineManager`.

## Consequences

+ Легко добавлять stages  
+ Подробные логи start/end/error  
- Нужно аккуратно разделять per-item state в `PipelineContext`
