# Multi-Platform Publishing

Универсальная публикация на несколько площадок через `src/publishers/`.

## PublisherManager

Получает готовый материал и публикует на все enabled/ready платформы.

```text
Publication
   ↓
PublisherManager
   ├── SocialMediaManager (adapt + social APIs)
   ↓
queue.db  (pending → processing → published|retry|failed)
   ↓
Telegram / WordPress / Dzen / VK / Webhook
+ Instagram / Facebook / Threads / X / LinkedIn / YouTube Community
```

## SocialMediaManager

Каталог: `src/publishers/social/`.

Автоматически:

- выбирает формат публикации;
- адаптирует текст под платформу;
- ограничивает длину;
- создаёт хэштеги;
- выбирает изображения;
- публикует через соответствующий API.

| Платформа | Особенности |
|-----------|-------------|
| Instagram | Single Image, Carousel, Caption, Alt Text, Hashtags, Reels (интерфейс) |
| Threads | адаптация длинного текста (лимит 500) |
| X (Twitter) | авто-сокращение до 280 |
| LinkedIn | деловой стиль (headline + takeaways + CTA) |
| Facebook | длинный пост + галерея |
| YouTube Community | community post |

## Очередь `data/queue.db`

Состояния: `pending`, `processing`, `published`, `failed`, `retry`.

`RetryManager` — экспоненциальные повторы + max attempts.

## PublicationResult

```json
{
  "status": "published",
  "platform": "instagram",
  "url": "instagram://media/123",
  "published_at": "2026-07-28T12:00:00+00:00",
  "duration": 0.42
}
```

## Analytics

`Statistics` → `platforms.social` — счётчики и `success_rate` по каждой соцсети.

## Конфиг

```json
{
  "PUBLISHERS": {
    "telegram": { "enabled": true },
    "wordpress": { "enabled": false, "base_url": "", "username": "", "app_password": "" },
    "dzen": { "enabled": false },
    "vk": { "enabled": false, "access_token": "", "owner_id": "" },
    "webhook": { "enabled": false, "url": "" },
    "instagram": { "enabled": false, "access_token": "", "ig_user_id": "" },
    "facebook": { "enabled": false, "access_token": "", "page_id": "" },
    "threads": { "enabled": false, "access_token": "", "threads_user_id": "" },
    "twitter": { "enabled": false, "access_token": "" },
    "linkedin": { "enabled": false, "access_token": "", "author_urn": "" },
    "youtube_community": { "enabled": false, "access_token": "", "channel_id": "", "endpoint": "" }
  }
}
```

Telegram использует существующий `telegram.TelegramPublisher` через адаптер.

Дополнительно: [instagram.md](instagram.md), [social.md](social.md).
