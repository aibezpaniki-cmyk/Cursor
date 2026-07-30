# telegram-ai-publisher

**Fully free, extensible system for automated content publishing.**

Открытая система автопостинга: RSS → AI обработка → Quality Control → Telegram  
(далее — Дзен, VK, WordPress).

> Knowledge Base: [knowledge/README.md](knowledge/README.md)  
> Docs: [docs/architecture.md](docs/architecture.md)

---

## Быстрый старт

```bash
git clone <repo-url>
cd telegram-ai-publisher

python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -c constraints.txt -e ".[dev]"

cp config/config.example.json config/config.json
# заполните BOT_TOKEN, CHANNEL_ID, AI_PROVIDERS
# опционально: export TAIPU_HOME=/path/to/checkout

taipu --help
taipu --agents
taipu --stats
```

> Console script: prefer **`taipu`**. An alias `tap` is installed for convenience,
> but **tappy/pytest-tap** also ships a `tap` script — use `taipu` in shared envs.
> Import package is `taipu` (not `tap`). See [docs/adr/0002-package-name.md](docs/adr/0002-package-name.md).

Подробнее: [docs/deployment.md](docs/deployment.md), [docs/configuration.md](docs/configuration.md)

---

## Архитектура

```mermaid
flowchart LR
  RSS[RSS] --> PIPE[Pipeline]
  PIPE --> AI[ProviderManager]
  AI --> QC[Quality]
  QC --> TG[Telegram]
  TG --> AN[Analytics]
```

Слои:

1. Sources (`RSSReader`)
2. Pipeline (`Collect → … → Publish`)
3. AI (`ProviderManager` + `PromptManager`)
4. Quality (`QualityChecker` + Dedup)
5. Publishers (`TelegramPublisher`)
6. Memory/Analytics (`publication_history`, `report.json`)

Полное описание: [docs/architecture.md](docs/architecture.md)  
Knowledge: [knowledge/architecture/README.md](knowledge/architecture/README.md)

---

## Knowledge Base

Каталог [knowledge/](knowledge/README.md) — главный источник знаний для людей и AI-агентов:

- архитектура, pipeline, providers, prompts
- quality, analytics, telegram, rss, sqlite
- examples, best practices, templates, decisions, FAQ

Технические гайды и ADR: [docs/](docs/project_tree.md), [docs/adr/](docs/adr/0001-project-architecture.md)

---

## Pipeline

```text
Collect → Normalize → Rewrite → Title → Summary → Validation → Publish
```

Флаги: `enable_rewrite`, `enable_title`, `enable_summary`, `enable_publish`.

Документы: [docs/pipeline.md](docs/pipeline.md), [knowledge/pipeline/README.md](knowledge/pipeline/README.md)

---

## Analytics

После каждого запуска обновляется `analytics/report.json`.

```bash
python src/main.py --stats
```

Документы: [docs/analytics.md](docs/analytics.md), [knowledge/analytics/README.md](knowledge/analytics/README.md)

---

## Multi-Agent Architecture

Специализированные AI-агенты в `src/agents/` — альтернативная оркестрация **без ломки** существующего Pipeline.

```bash
python src/main.py --agents
```

Поток:

```text
RSS → Research → Memory → Rewrite → Title → Summary → SEO → Quality → Publisher → Analytics
```

```mermaid
flowchart TD
  subgraph AgentManager
    RSS[RSS] --> Research[ResearchAgent]
    Research --> Memory[MemoryAgent]
    Memory --> Rewrite[RewriteAgent]
    Rewrite --> Title[TitleAgent]
    Title --> Summary[SummaryAgent]
    Summary --> SEO[SEOAgent]
    SEO --> Quality[QualityAgent]
    Quality --> Publisher[PublisherAgent]
    Publisher --> Analytics[AnalyticsAgent]
  end
  Analytics --> Report[AgentReport]
  Quality -.->|soft abort| Analytics
```

`AgentManager` запускает цепочку, передаёт результаты дальше, собирает `AgentReport`, пишет тайминги в `logs/agents.log` и продолжает работу при ошибке отдельного агента.

Документы: [docs/agents.md](docs/agents.md), [knowledge/agents/README.md](knowledge/agents/README.md)

---

## Long-Term Memory

SQLite-память `data/memory.db`: сущности, факты, темы, публикации, эмбеддинги.

`MemoryManager` принимает `ResearchReport`, обновляет базу и Knowledge Graph, ищет похожие публикации/темы.

Лог: `logs/memory.log`

Документы: [docs/memory.md](docs/memory.md), [knowledge/memory/README.md](knowledge/memory/README.md)

---

## Knowledge Graph

Связи между сущностями (компания → продукт, человек → компания, …):

```mermaid
flowchart LR
  OpenAI[OpenAI] -->|produces| ChatGPT
  OpenAI -->|produces| GPT4[GPT-4]
  OpenAI -->|produces| GPT5[GPT-5]
  Microsoft -->|partners_with| OpenAI
  Google -->|produces| Gemini
  Anthropic -->|produces| Claude
```

`EntityResolver` связывает псевдонимы: OpenAI / Open AI / ChatGPT / GPT / GPT-4 / GPT-5.

Документы: [docs/knowledge_graph.md](docs/knowledge_graph.md), [knowledge/knowledge_graph/README.md](knowledge/knowledge_graph/README.md)

---

## Parser Layer

Multi-parser слой в `src/parsers/` извлекает полный текст статьи по URL.

```text
Firecrawl → ScrapeCreators → HTML Parser → Error
```

```mermaid
flowchart TD
  URL[URL] --> PM[ParserManager]
  PM --> FC[Firecrawl]
  FC -->|fail| SC[ScrapeCreators]
  SC -->|fail| HTML[HtmlParser]
  FC -->|ok| PA[ParsedArticle]
  SC -->|ok| PA
  HTML -->|ok| PA
  HTML -->|fail| ERR[ParserError]
  PA --> RM[ResearchManager]
  RM --> RA[ResearchAgent]
```

- Единый объект: `ParsedArticle` (`title`, `content`, `author`, `published_at`, `language`, `url`, `images`, `metadata`)
- Кэш: `cache/` — один URL не скачивается повторно
- `ResearchManager` знает только `ParserManager`, не конкретный парсер
- Конфиг: `FIRECRAWL` / `SCRAPECREATORS` / `HTML` (`enabled`, `timeout`, `api_key`)
- Логи: парсер, время, размер статьи

Документы: [docs/parsers.md](docs/parsers.md), [knowledge/parsers/README.md](knowledge/parsers/README.md)

---

## Multi-Platform Publishing

Универсальная публикация через `src/publishers/`:

```text
Telegram · WordPress · Dzen · VK · Webhook
+ Social: Instagram · Facebook · Threads · X · LinkedIn · YouTube Community
```

```mermaid
flowchart TD
  Pub[Ready Publication] --> PM[PublisherManager]
  PM --> SM[SocialMediaManager]
  PM --> Q[(queue.db)]
  Q --> TG[Telegram]
  Q --> WP[WordPress]
  Q --> DZ[Dzen]
  Q --> VK[VK]
  Q --> WH[Webhook]
  SM --> IG[Instagram]
  SM --> FB[Facebook]
  SM --> TH[Threads]
  SM --> X[X Twitter]
  SM --> LI[LinkedIn]
  SM --> YT[YouTube Community]
  TG --> R[PublicationResult]
  WP --> R
  DZ --> R
  VK --> R
  WH --> R
  IG --> R
  FB --> R
  TH --> R
  X --> R
  LI --> R
  YT --> R
```

- Очередь: `data/queue.db` (`pending` / `processing` / `published` / `failed` / `retry`)
- `RetryManager` — экспоненциальные повторы
- Telegram использует существующий `TelegramPublisher` через адаптер
- `SocialMediaManager` адаптирует формат, длину, хэштеги и изображения под каждую соцсеть
- Analytics: разделы `platforms` и `platforms.social`

Документы: [docs/publishers.md](docs/publishers.md), [knowledge/publishers/README.md](knowledge/publishers/README.md)

---

## AI Content Studio

Интеллектуальная адаптация одного материала под разные площадки (`src/content_studio/`).

```mermaid
flowchart TD
  Pub[Publication] --> CM[ContentManager]
  CM --> VER[Platform versions]
  CM --> HD[Headlines + CTR]
  CM --> IMG[Image prompts 16:9 / 1:1 / 9:16]
  CM --> SEO[SEO + Quality]
  CM --> CAL[Content Calendar]
  VER --> META[metadata.content_studio]
  META --> AN[Analytics Content Studio]
```

`ContentManager` создаёт версии для:

Telegram · Дзен · WordPress · VK · Instagram · Facebook · Threads · X · LinkedIn · YouTube Community

Для каждой платформы: длина, стиль, эмодзи, CTA, хэштеги, SEO, структура, лимиты.

- `HeadlineGenerator` — несколько заголовков + CTR
- `ImagePromptGenerator` — промпты 16:9 / 1:1 / 9:16
- `SEOOptimizer` — title / description / keywords / slug
- `QualityOptimizer` — читаемость, уникальность, CTA, headline
- `ContentCalendar` — расписание с учётом лучшего времени

Analytics: раздел `content_studio` (CTR прогноз, оценки, рекомендации).

Документы: [docs/content_studio.md](docs/content_studio.md), [knowledge/content_studio/README.md](knowledge/content_studio/README.md)

---

## Возможности

- RSS / Atom ingestion
- Multi-parser article fetch (Firecrawl / ScrapeCreators / HTML)
- AI rewrite с fallback провайдеров
- File-based prompts
- Quality Control + duplicate detection
- Multi-platform publishing (Telegram / WordPress / Dzen / VK / Webhook + social networks)
- AI Content Studio (multi-platform content adaptation)
- Telegram Bot API publishing (`requests`)
- AI Memory + recommendations
- Multi-Agent System (`AgentManager`)
- Long-term Memory + Knowledge Graph (`data/memory.db`)
- Knowledge Base для разработчиков и агентов

Планируется: scheduler, image pipeline, CI/Docker.

---

## Roadmap

См. [docs/roadmap.md](docs/roadmap.md) и [knowledge/roadmap/README.md](knowledge/roadmap/README.md).

### Сделано

- Foundation → Telegram → Database → RSS
- Processor / Providers / PromptManager
- Pipeline / Quality / Analytics
- Knowledge Base + docs/ADR
- Multi-Agent System (`src/agents/`)
- Multi Parser Layer (`src/parsers/`)
- Long-Term Memory + Knowledge Graph (`src/memory/`)
- Multi-Platform Publishing (`src/publishers/`)
- Social Media Publishing (`src/publishers/social/`, `SocialMediaManager`)
- AI Content Studio (`src/content_studio/`, `ContentManager`)

### Далее

- Scheduler
- Image generation
- Packaging / CI

---

## Структура проекта

См. [docs/project_tree.md](docs/project_tree.md).

Основные пути:

- `src/` — код
- `src/agents/` — multi-agent слой
- `src/parsers/` — multi-parser слой
- `src/memory/` — long-term memory / knowledge graph
- `src/publishers/` — multi-platform publishing
- `src/publishers/social/` — Instagram / Facebook / Threads / X / LinkedIn / YouTube Community
- `src/content_studio/` — AI Content Studio
- `knowledge/` — база знаний
- `docs/` — гайды и ADR
- `prompts/` — шаблоны промптов
- `config/` — конфигурация
- `analytics/` — отчёты
- `cache/` — кэш спарсенных URL
- `data/memory.db` — память сущностей и связей
- `data/queue.db` — очередь публикаций
- `logs/agents.log` / `logs/memory.log`

---

## License

MIT. См. [LICENSE](LICENSE).
