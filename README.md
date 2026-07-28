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
pip install -r requirements.txt

cp config/config.example.json config/config.json
# заполните BOT_TOKEN, CHANNEL_ID, AI_PROVIDERS

python src/main.py
python src/main.py --agents
python src/main.py --stats
```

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
RSS → Research → Rewrite → Title → Summary → SEO → Quality → Publisher → Analytics
```

```mermaid
flowchart TD
  subgraph AgentManager
    RSS[RSS] --> Research[ResearchAgent]
    Research --> Rewrite[RewriteAgent]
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

## Возможности

- RSS / Atom ingestion
- AI rewrite с fallback провайдеров
- File-based prompts
- Quality Control + duplicate detection
- Telegram Bot API publishing (`requests`)
- AI Memory + recommendations
- Multi-Agent System (`AgentManager`)
- Knowledge Base для разработчиков и агентов

Планируется: scheduler, Дзен/VK/WordPress, image pipeline, CI/Docker.

---

## Roadmap

См. [docs/roadmap.md](docs/roadmap.md) и [knowledge/roadmap/README.md](knowledge/roadmap/README.md).

### Сделано

- Foundation → Telegram → Database → RSS
- Processor / Providers / PromptManager
- Pipeline / Quality / Analytics
- Knowledge Base + docs/ADR
- Multi-Agent System (`src/agents/`)

### Далее

- Scheduler
- Multi-platform publishers
- Image generation
- Packaging / CI

---

## Структура проекта

См. [docs/project_tree.md](docs/project_tree.md).

Основные пути:

- `src/` — код
- `src/agents/` — multi-agent слой
- `knowledge/` — база знаний
- `docs/` — гайды и ADR
- `prompts/` — шаблоны промптов
- `config/` — конфигурация
- `analytics/` — отчёты
- `logs/agents.log` — лог агентов

---

## License

MIT. См. [LICENSE](LICENSE).
