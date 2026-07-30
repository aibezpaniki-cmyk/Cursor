# FAQ

## Где секреты?

Только в `config/config.json` (gitignore). Пример — `config/config.example.json`.

## Почему AI не переписывает текст?

Проверьте `AI_PROVIDERS`, флаги `enable_rewrite`, логи `ProviderManager`.

## Почему пост не уходит в Telegram?

Бот должен быть админом канала. Смотрите `PublishStage` и quality report (`valid` / `duplicates`).

## Как посмотреть аналитику?

```bash
python src/main.py --stats
```

Полный FAQ: [../../docs/faq.md](../../docs/faq.md)
