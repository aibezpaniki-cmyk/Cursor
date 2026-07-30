# Social Media Publishing

Слой `src/publishers/social/` и `SocialMediaManager`.

## Файлы

- `formatting.py` — лимиты, хэштеги, изображения, адаптация текста
- `base.py` — общий Bearer/Graph transport
- `instagram_publisher.py`
- `facebook_publisher.py`
- `threads_publisher.py`
- `twitter_publisher.py`
- `linkedin_publisher.py`
- `youtube_community_publisher.py`
- `social_media_manager.py`

## Поток

```text
PublishPayload
   → adapt_for_platform(platform)
   → SocialPost (format / caption / hashtags / images / alt_text)
   → *Publisher._send → API
```

`PublisherManager.process_due` вызывает `SocialMediaManager.adapt` для платформ из
`SOCIAL_PLATFORMS` перед публикацией.
