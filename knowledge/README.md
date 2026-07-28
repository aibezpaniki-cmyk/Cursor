# Knowledge Base

Главный источник знаний проекта **telegram-ai-publisher** для разработчиков и AI-агентов.

Код приложения здесь не меняется: Knowledge Base описывает уже существующую архитектуру и правила расширения.

## Навигация

| Раздел | Описание |
|--------|----------|
| [architecture](architecture/README.md) | Общая архитектура |
| [providers](providers/README.md) | AI-провайдеры и fallback |
| [pipeline](pipeline/README.md) | Конвейер обработки |
| [agents](agents/README.md) | Multi-Agent Architecture |
| [parsers](parsers/README.md) | Multi Parser Layer |
| [memory](memory/README.md) | Long-Term Memory |
| [knowledge_graph](knowledge_graph/README.md) | Knowledge Graph |
| [publishers](publishers/README.md) | Multi-Platform Publishing |
| [content_studio](content_studio/README.md) | AI Content Studio |
| [prompts](prompts/README.md) | PromptManager и шаблоны |
| [quality](quality/README.md) | Quality Control и дедупликация |
| [analytics](analytics/README.md) | AI Memory и статистика |
| [telegram](telegram/README.md) | Telegram Bot API publisher |
| [rss](rss/README.md) | RSS / Atom ingestion |
| [sqlite](sqlite/README.md) | SQLite-хранилище |
| [python](python/README.md) | Python-соглашения проекта |
| [deployment](deployment/README.md) | Запуск и деплой |
| [roadmap](roadmap/README.md) | План развития |
| [decisions](decisions/README.md) | Архитектурные решения |
| [examples](examples/README.md) | Примеры расширения |
| [faq](faq/README.md) | Частые вопросы |
| [best_practices](best_practices/README.md) | Лучшие практики |
| [templates](templates/README.md) | Шаблоны документов и кода |

## Документация `docs/`

Подробные гайды: [../docs/architecture.md](../docs/architecture.md)  
ADR: [../docs/adr/](../docs/adr/)

## Быстрый ориентир для AI-агента

1. Не ломать публичные API `TelegramPublisher`, `RSSReader`, `Database`.
2. Новые AI-бэкенды — через `BaseProvider` + `ProviderFactory` / `ProviderManager`.
3. Новые шаги обработки — через `PipelineStage` + `PipelineManager`.
4. Специализированная AI-логика — через `BaseAgent` + `AgentManager` (`src/agents/`), не ломая Pipeline.
5. Промпты — только файлы в `prompts/*.txt` через `PromptManager`.
6. Перед публикацией обязательны Quality + Dedup.
7. После публикации обновляются Analytics / AI Memory.
