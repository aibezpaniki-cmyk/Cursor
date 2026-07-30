# Instagram Publisher

Адаптер Graph API: `src/publishers/social/instagram_publisher.py`.

## Поддержка

- Single Image
- Carousel
- Caption
- Alt Text
- Hashtags
- Reels (интерфейс / выбор формата `media_type=REELS`)

## Конфиг

```json
{
  "PUBLISHERS": {
    "instagram": {
      "enabled": true,
      "access_token": "YOUR_IG_ACCESS_TOKEN",
      "ig_user_id": "YOUR_IG_USER_ID",
      "timeout": 30
    }
  }
}
```

Формат выбирается автоматически (`choose_instagram_format`) или через
`metadata.instagram_format` / `metadata.reels` / `metadata.video`.
