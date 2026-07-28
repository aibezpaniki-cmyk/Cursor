# Пример: новый RSS source

В `config/config.json`:

```json
"RSS_FEEDS": [
  "https://example.com/rss.xml",
  "https://news.example.org/atom.xml"
]
```

`RSSReader.fetch()` объединит записи. Ошибка одной ленты будет залогирована, остальные продолжат работу.

Код: `src/rss.py`.
