# API (внутренний)

Публичные классы/методы модулей проекта.

## TelegramPublisher

- `send_message(text) -> bool`
- `send_photo(path, caption="") -> bool`
- `send_photo_url(url, caption="") -> bool`
- `healthcheck() -> bool`

## RSSReader

- `fetch() -> list[RSSEntry]`

## Database

- `initialize() -> bool`
- `is_published(url) -> bool`
- `add_publication(...) -> bool`
- `get_last_publications(limit=20) -> list[dict]`
- `count_publications() -> int`

## ProviderManager

- `rewrite(publication, prompt="telegram") -> Publication`

## PromptManager

- `load(name) -> str`
- `render(name, variables=None) -> str`

## PipelineManager

- `run() -> dict[str, int]`

## QualityChecker

- `check(title, text, source="") -> QualityReport`
