# ADR 0011: Social Media Publishing

## Status

Accepted

## Context

Нужен единый слой публикации в Instagram, Facebook, Threads, X, LinkedIn и
YouTube Community с автоматической адаптацией контента, без ломки существующего
`PublisherManager` / Telegram / Pipeline.

## Decision

- Каталог `src/publishers/social/` с адаптерами на платформу.
- `SocialMediaManager` выбирает формат, режет текст, генерирует хэштеги,
  подбирает изображения и вызывает API.
- Социальные адаптеры регистрируются рядом с classic publishers в
  `PublisherManager`.
- Analytics получает `platforms.social` со статистикой по каждой сети.

## Consequences

- Instagram: Single Image / Carousel / Caption / Alt Text / Hashtags / Reels interface.
- Threads: long-text adaptation; X: auto-shorten; LinkedIn: business style.
- Секреты остаются в gitignored `config/config.json`.
- Публичные API Pipeline / Telegram не меняются.
