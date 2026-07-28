# Decision: SQLite local storage

## Status

Accepted

## Context

Нужно локальное, бесплатное, zero-ops хранилище.

## Decision

Использовать один файл `data/publisher.db` для publications, dedup и analytics history.

## Consequences

+ Простой деплой  
+ Нет внешнего DB-сервиса  
- Не рассчитано на огромный multi-node кластер (пока)
