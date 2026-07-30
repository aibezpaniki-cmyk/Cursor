# ADR 0003: Pipeline

## Status

Accepted

## Context

Обработка контента включает много необязательных шагов.

## Decision

Каждый шаг — `PipelineStage`, оркестрация — `PipelineManager`, флаги `enable_*`.

## Consequences

Прозрачные логи и простое расширение. Per-item state живёт в `PipelineContext`.
