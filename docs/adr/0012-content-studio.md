# ADR 0012: AI Content Studio

## Status

Accepted

## Context

Один исходный материал нужно адаптировать под множество площадок
(длина, стиль, CTA, хэштеги, SEO, изображения) без ломки Pipeline,
PublisherManager и Telegram API.

## Decision

- Пакет `src/content_studio/` с `ContentManager` и специализированными генераторами.
- Адаптация эвристическая (offline-safe); результат пишется в
  `publication.metadata["content_studio"]`.
- `PublishStage` опционально вызывает Studio перед publish.
- Analytics получает раздел `content_studio`.

## Consequences

- Можно получать версии для Telegram / Дзен / WordPress / VK / Instagram /
  Facebook / Threads / X / LinkedIn / YouTube Community из одного Publication.
- ImagePromptGenerator поддерживает 16:9, 1:1, 9:16.
- Публичные API существующих менеджеров не меняются.
