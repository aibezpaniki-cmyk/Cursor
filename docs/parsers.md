# Parser Layer

См. [../knowledge/parsers/README.md](../knowledge/parsers/README.md)

## Fallback

```mermaid
flowchart TD
  URL[URL] --> Cache{cache hit?}
  Cache -->|yes| PA[ParsedArticle]
  Cache -->|no| FC[FirecrawlParser]
  FC -->|ok| PA
  FC -->|fail| SC[ScrapeCreatorsParser]
  SC -->|ok| PA
  SC -->|fail| HTML[HtmlParser]
  HTML -->|ok| PA
  HTML -->|fail| ERR[ParserError]
```

## Components

| Module | Role |
|--------|------|
| `base_parser.py` | `BaseParser`, `ParsedArticle`, `ParserError` |
| `firecrawl_parser.py` | Official Firecrawl API |
| `scrapecreators_parser.py` | ScrapeCreators social API |
| `html_parser.py` | requests + BeautifulSoup + readability-lxml |
| `parser_manager.py` | fallback chain + logging + cache |
| `research_manager.py` | facade used by ResearchAgent |
| `cache.py` | URL disk cache under `cache/` |
