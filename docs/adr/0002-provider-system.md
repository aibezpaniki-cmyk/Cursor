# ADR 0002: Provider System

## Status

Accepted

## Context

Нужна замена AI-бэкендов без переписывания Processor/Pipeline.

## Decision

Контракт `BaseProvider` + `ProviderManager` fallback (OpenRouter → Hydra → HuggingFace).

## Consequences

Высокая устойчивость. Новые провайдеры добавляются как адаптеры.
