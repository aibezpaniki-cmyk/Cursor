# AI Content Studio

Интеллектуальная адаптация одного материала под разные площадки.

Код: `src/content_studio/`

## ContentManager

```text
Publication
   ↓
ContentManager.adapt()
   ↓
StudioPackage
   ├── versions[platform] → ContentVersion
   ├── headlines (CTR)
   ├── calendar
   └── recommendations
```

Платформы: Telegram, Дзен, WordPress, VK, Instagram, Facebook, Threads, X, LinkedIn, YouTube Community.

Для каждой платформы адаптируются: длина, стиль, эмодзи, CTA, хэштеги, SEO, структура, лимиты.

## Модули

| Модуль | Назначение |
|--------|------------|
| `platform_adapter.py` | лимиты и структура |
| `style_adapter.py` | тон / эмодзи |
| `headline_generator.py` | заголовки + CTR |
| `hashtag_generator.py` | хэштеги |
| `cta_generator.py` | CTA |
| `image_prompt_generator.py` | промпты 16:9 / 1:1 / 9:16 |
| `seo_optimizer.py` | title / description / keywords / slug |
| `quality_optimizer.py` | читаемость, уникальность, CTA, headline |
| `content_calendar.py` | расписание публикаций |

## Analytics

Раздел `content_studio` в `analytics/report.json`:

- CTR прогноз
- оценка заголовков
- оценка CTA
- рекомендации

## Конфиг

```json
{
  "enable_content_studio": true,
  "CONTENT_STUDIO": {
    "enabled": true,
    "calendar_frequency": "standard",
    "platforms": []
  }
}
```

Пустой `platforms` = все поддерживаемые площадки.

## Интеграция

- `PublishStage` вызывает `adapt_to_metadata` перед публикацией (не ломает Telegram API).
- `AnalyticsService.attach_content_studio`.
