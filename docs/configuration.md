# Configuration

Файл: `config/config.json` (не коммитится).  
Пример: `config/config.example.json`.

## Основные ключи

- `BOT_TOKEN`, `CHANNEL_ID`
- `RSS_FEEDS`
- `AI_PROVIDERS`
- `enable_rewrite` / `enable_title` / `enable_summary` / `enable_publish`
- `minimum_quality_score`
- `duplicate_threshold`
- `forbidden_words`

Загрузка и валидация: `src/config.py`.
