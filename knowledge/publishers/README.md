# Multi-Platform Publishing

Универсальная публикация на несколько площадок через `src/publishers/`.

## PublisherManager

Получает готовый материал и публикует на все enabled/ready платформы.

```text
Publication
   ↓
PublisherManager
   ↓
queue.db  (pending → processing → published|retry|failed)
   ↓
Telegram / WordPress / Dzen / VK / Webhook
```

## Очередь `data/queue.db`

Состояния: `pending`, `processing`, `published`, `failed`, `retry`.

`RetryManager` — экспоненциальные повторы + max attempts.

## PublicationResult

```json
{
  "status": "published",
  "platform": "telegram",
  "url": "telegram:@channel",
  "published_at": "2026-07-28T12:00:00+00:00",
  "duration": 0.42
}
```

## Конфиг

```json
{
  "PUBLISHERS": {
    "telegram": { "enabled": true },
    "wordpress": { "enabled": false, "base_url": "", "username": "", "app_password": "" },
    "dzen": { "enabled": false },
    "vk": { "enabled": false, "access_token": "", "owner_id": "" },
    "webhook": { "enabled": false, "url": "" }
  }
}
```

Telegram использует существующий `telegram.TelegramPublisher` через адаптер.
