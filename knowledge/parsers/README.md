# Parser Layer

Слой извлечения полного текста статей из URL. Не ломает Pipeline / Agents.

## Запуск

Парсеры используются через `ResearchManager` → `ParserManager`
(в multi-agent режиме `ResearchAgent` вызывает только `ResearchManager`).

```bash
pip install -r requirements.txt
python src/main.py --agents
```

Кэш URL: `cache/` (повторный запрос того же URL не качается заново).

## Fallback

```text
Firecrawl
  ↓
ScrapeCreators
  ↓
HTML Parser
  ↓
ParserError
```

## ParsedArticle

Единый объект ответа:

- `title`, `content`, `author`, `published_at`
- `language`, `url`, `images`, `metadata`

## Конфиг

```json
{
  "FIRECRAWL": { "enabled": true, "api_key": "...", "timeout": 60 },
  "SCRAPECREATORS": { "enabled": true, "api_key": "...", "timeout": 45 },
  "HTML": { "enabled": true, "timeout": 30 }
}
```

## ResearchManager

Знает только `ParserManager`. Не знает, какой парсер реально отработал.
