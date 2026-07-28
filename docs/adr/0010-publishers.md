# ADR 0010: Multi-Platform Publishing

## Status

Accepted

## Context

Проект должен публиковать один материал сразу на несколько площадок
без ломки существующего Telegram publisher и Pipeline.

## Decision

- Пакет `src/publishers/` с `BasePublisher` и адаптерами.
- `PublisherManager` + SQLite очередь `data/queue.db` + `RetryManager`.
- Telegram адаптер оборачивает существующий `telegram.TelegramPublisher`.
- `PublishStage` использует `PublisherManager`, если он передан в context.

## Consequences

- Можно включать WordPress / VK / Webhook / Dzen через config.
- Analytics получает раздел `platforms`.
- Публичные API Telegram / Pipeline не ломаются.
