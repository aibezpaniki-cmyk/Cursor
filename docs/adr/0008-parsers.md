# ADR 0008: Multi Parser Layer

## Status

Accepted

## Context

RSS summary часто слишком короткий для качественного rewrite. Нужен слой
извлечения полного текста URL с несколькими бэкендами и единым результатом.

## Decision

- Пакет `src/parsers/` с `BaseParser`, `ParsedArticle`, `ParserManager`.
- Fallback: Firecrawl → ScrapeCreators → HTML → error.
- Дисковый кэш `cache/` по URL.
- `ResearchManager` использует только `ParserManager` и скрывает конкретный парсер.
- Конфиг: `FIRECRAWL`, `SCRAPECREATORS`, `HTML` (`enabled`, `timeout`, `api_key`).

## Consequences

- ResearchAgent может обогащать текст через ResearchManager.
- Pipeline / Agents публичные API не ломаются.
- Секреты парсеров только в gitignored `config/config.json`.
