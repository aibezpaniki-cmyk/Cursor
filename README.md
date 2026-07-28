# telegram-ai-publisher

**Fully free, extensible system for automated content publishing.**

`telegram-ai-publisher` is an open-source project aimed at building a complete,
cost-free pipeline for collecting, preparing, and publishing content.
The first target platform is **Telegram**. The architecture is designed so that
additional publishers can be added later without rewriting the core.

> Status: **Telegram publisher ready** — config, logging, and Bot API publishing work.
> RSS, AI rewrite, and image generation are not implemented yet.

---

## Description

The goal of this project is to provide a modular automation stack that:

1. Collects content from sources (for example, RSS)
2. Stores and tracks processed items
3. Rewrites / adapts text for the target channel
4. Optionally prepares images
5. Publishes on a schedule to supported platforms

Everything should remain **free to run** and easy to extend.

---

## Features

### Available now

- JSON configuration with required-field validation
- Unified logging (console + `logs/app.log`)
- SQLite publication storage (`data/publisher.db`)
- RSS / Atom feed reader (`feedparser`, multi-feed)
- End-to-end pipeline: RSS → Normalize → AI → Validation → Telegram
- Staged AI Content Pipeline (`src/pipeline/`, `PipelineManager`)
- Quality control & duplicate detection (`src/quality/`)
- AI Memory & Analytics (`src/analytics/`, `analytics/report.json`)
- Pluggable AI providers with automatic fallback (`ProviderManager`)
- Publish text messages via official Telegram Bot API
- Publish photos from a local file or public URL
- Publisher healthcheck (`getMe` + channel access)

### Planned next

- AI-assisted text rewriting (via free/local providers where possible)
- Image preparation for posts
- Scheduled publishing

### Planned multi-platform support

| Platform   | Status      |
|------------|-------------|
| Telegram   | Available   |
| Дзен       | Planned     |
| VK         | Planned     |
| WordPress  | Planned    |

---

## Architecture

The project follows a layered, plugin-oriented design so each concern stays
isolated and replaceable:

```text
Sources (RSS, …)
        │
        ▼
   Ingestion / Dedup
        │
        ▼
   Storage (database)
        │
        ▼
   Rewrite / Adapt
        │
        ▼
   Image pipeline (optional)
        │
        ▼
   Publisher adapters
   ├── Telegram
   ├── Дзен      (future)
   ├── VK        (future)
   └── WordPress (future)
        │
        ▼
   Scheduler / Orchestrator
```

### Design principles

- **Extensibility** — publishers and sources are adapters behind stable interfaces
- **Separation of concerns** — config, logging, storage, rewrite, media, and publish are separate modules
- **Free-first** — prefer free APIs, local models, and open tools
- **Observability** — logging and clear runtime directories (`logs/`, `data/`)
- **Testability** — `tests/` mirrors future module coverage

---

## Project structure

```text
telegram-ai-publisher/
├── CHANGELOG.md
├── LICENSE
├── README.md
├── requirements.txt
├── .gitignore
├── config/                 # Configuration files
│   └── config.example.json # Example settings (copy to config.json)
├── data/                   # Runtime / persistent data
│   └── publisher.db        # SQLite DB (created at runtime)
├── logs/                   # Application logs
├── images/                 # Generated or prepared images
├── prompts/                # Prompt templates (*.txt)
│   ├── telegram.txt
│   ├── dzen.txt
│   ├── vk.txt
│   ├── wordpress.txt
│   ├── summary.txt
│   ├── title.txt
│   └── seo.txt
├── analytics/
│   └── report.example.json # Analytics report template
├── src/
│   ├── main.py             # Application entry point
│   ├── config.py           # Configuration loading
│   ├── logger.py           # Logging setup
│   ├── database.py         # Persistence layer
│   ├── rss.py              # RSS / feed ingestion
│   ├── processor.py        # Content processing layer
│   ├── pipeline/           # AI content pipeline stages
│   │   ├── __init__.py
│   │   ├── base.py
│   │   ├── manager.py
│   │   ├── collect.py
│   │   ├── normalize.py
│   │   ├── rewrite.py
│   │   ├── title.py
│   │   ├── summary.py
│   │   ├── validation.py
│   │   └── publish.py
│   ├── quality/            # Quality control & deduplication
│   │   ├── __init__.py
│   │   ├── quality_checker.py
│   │   ├── duplicate_detector.py
│   │   └── similarity.py
│   ├── analytics/          # AI memory, stats, recommendations
│   │   ├── __init__.py
│   │   ├── publication_history.py
│   │   ├── statistics.py
│   │   ├── topic_detector.py
│   │   ├── style_analyzer.py
│   │   └── recommendations.py
│   ├── providers/          # AI provider adapters + ProviderManager
│   │   ├── __init__.py
│   │   ├── base_provider.py
│   │   ├── mock_provider.py
│   │   ├── openrouter_provider.py
│   │   ├── hydra_provider.py
│   │   ├── huggingface_provider.py
│   │   ├── provider_factory.py
│   │   ├── provider_manager.py
│   │   ├── prompt_manager.py
│   │   └── settings.py
│   ├── telegram.py         # Telegram publisher adapter
│   ├── rewrite.py          # Text rewriting
│   ├── image.py            # Image preparation
│   ├── scheduler.py        # Scheduling / orchestration
│   └── utils.py            # Shared helpers
└── tests/                  # Automated tests
    └── test_prompt_manager.py
```

---

## Requirements

- Python 3.11+ (recommended)
- Dependencies: see `requirements.txt` (`requests`, `feedparser`)

---

## Installation

```bash
git clone https://github.com/<org>/telegram-ai-publisher.git
cd telegram-ai-publisher

python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate

pip install -r requirements.txt
```

---

## Настройка Telegram Bot

### 1. Получить `BOT_TOKEN`

1. Откройте Telegram и найдите [@BotFather](https://t.me/BotFather)
2. Отправьте `/newbot` и следуйте инструкциям
3. Скопируйте выданный токен вида `123456789:AA...`

### 2. Узнать `CHANNEL_ID`

Вариант A — публичный канал:

1. Создайте канал и задайте username (например `@my_channel`)
2. Используйте `@my_channel` как `CHANNEL_ID`

Вариант B — числовой id:

1. Добавьте бота в канал как **администратора** (право публиковать сообщения)
2. Опубликуйте любой пост в канале
3. Откройте в браузере:
   `https://api.telegram.org/bot<BOT_TOKEN>/getUpdates`
4. Найдите `"chat":{"id":-100...}` — это и есть `CHANNEL_ID`

> Бот **обязан** быть администратором канала, иначе публикация не сработает.

### 3. Создать конфиг

```bash
cp config/config.example.json config/config.json
```

Отредактируйте `config/config.json`:

```json
{
  "BOT_TOKEN": "123456789:AA...",
  "CHANNEL_ID": "@your_channel_username",
  "TIMEZONE": "Europe/Moscow",
  "LOG_LEVEL": "INFO",
  "ai_provider": "auto",
  "enable_rewrite": true,
  "enable_title": true,
  "enable_summary": true,
  "enable_publish": true,
  "RSS_FEEDS": [
    "https://example.com/rss.xml"
  ],
  "AI_PROVIDERS": {
    "openrouter": {
      "enabled": true,
      "api_key": "YOUR_OPENROUTER_API_KEY",
      "base_url": "https://openrouter.ai/api/v1",
      "model": "openai/gpt-4o-mini"
    }
  }
}
```

Файл `config/config.json` не коммитится (секреты).

### 4. Запустить проект

```bash
python src/main.py
```

При успешном запуске выполняется полный цикл:

1. Загрузка конфигурации и логгера
2. Инициализация SQLite (`data/publisher.db`)
3. Чтение RSS-лент
4. Публикация новых записей в Telegram
5. Сохранение результата в базу (`success` / `failed`)
6. Итоговая статистика в логе

Логи пишутся в консоль и в `logs/app.log`.

---

## База данных

Хранилище публикаций реализовано на **SQLite** (стандартная библиотека Python).
Сторонние ORM и драйверы не используются.

### Где хранится файл

База создаётся автоматически при первом запуске:

```text
data/publisher.db
```

Каталог `data/` тоже создаётся при необходимости. Файл базы не коммитится в git
(см. `.gitignore`).

### Структура таблицы `publications`

| Поле           | Тип     | Описание                                      |
|----------------|---------|-----------------------------------------------|
| `id`           | INTEGER | Первичный ключ, `AUTOINCREMENT`               |
| `source`       | TEXT    | Источник записи (например, rss / manual)      |
| `title`        | TEXT    | Заголовок                                     |
| `url`          | TEXT    | Уникальный URL публикации (`UNIQUE`)          |
| `published_at` | TEXT    | Время записи в ISO-8601 (UTC)                 |
| `status`       | TEXT    | Статус (`success`, `failed`, …)               |
| `notes`        | TEXT    | Произвольные заметки                          |

### API (`src/database.py`)

Класс `Database`:

- `initialize()` — создать файл БД и таблицу при отсутствии
- `is_published(url)` — проверить, есть ли уже URL
- `add_publication(source, title, url, status, notes="")` — добавить запись
- `get_last_publications(limit=20)` — последние записи
- `count_publications()` — общее число публикаций

При запуске `python src/main.py` база инициализируется и в лог пишется
текущее количество публикаций.

---

## RSS

Чтение лент реализовано в `src/rss.py` через библиотеку **feedparser**.
Дальше записи проходят через дедупликацию в Database и публикацию в Telegram
(см. раздел «Первый полный цикл работы»).

### Как добавить несколько RSS-лент

В `config/config.json` укажите массив URL:

```json
"RSS_FEEDS": [
  "https://example.com/rss.xml",
  "https://news.example.org/atom.xml",
  "https://blog.example.net/feed"
]
```

Пустой список допустим: модуль просто вернёт 0 записей и напишет предупреждение в лог.

### Поддерживаемые форматы

`feedparser` понимает распространённые форматы лент:

- RSS 0.9x / 1.0 / 2.0
- Atom 0.3 / 1.0
- CDF и ряд смешанных / неидеальных лент (best-effort)

Каждая запись нормализуется в `RSSEntry`:

| Поле        | Описание                          |
|-------------|-----------------------------------|
| `title`     | Заголовок                         |
| `url`       | Ссылка на материал                |
| `published` | Дата публикации / обновления      |
| `summary`   | Краткое описание / summary        |
| `source`    | URL исходной ленты                |

Ошибка одной ленты логируется; остальные ленты продолжают обрабатываться.

При запуске `python src/main.py` записи из лент участвуют в полном цикле публикации.

---

## Первый полный цикл работы

`main.py` связывает готовые модули без изменения их внутренней логики:

```text
Config → Logger → Database → RSSReader → Processor → TelegramPublisher
                                      │
                                      ▼
                           RSSEntry → Publication
                                      │
                    ┌─────────────────┴─────────────────┐
                    │ url уже в БД?                     │
                    ▼                                   ▼
              пропуск + лог                    отправить Publication
              «Пропущено                       в Telegram
               (уже опубликовано)»                  │
                                             ┌──────┴──────┐
                                             ▼             ▼
                                          success       failed
                                          сохранить     сохранить
                                          в Database    в Database
```

### Шаги

1. Загрузить `config/config.json`
2. Инициализировать логгер
3. Инициализировать `Database` (`data/publisher.db`)
4. Инициализировать `RSSReader` из `RSS_FEEDS`
5. Инициализировать `TelegramPublisher` и `Processor`
6. Получить список записей через `RSSReader.fetch()`
7. Для каждой записи:
   - если `Database.is_published(url)` — пропустить
   - иначе `Processor.process(entry)` → `Publication`
   - отправить в Telegram сообщение:

```text
📰 {publication.title}

{publication.url}
```

   - при успехе — `add_publication(..., status="success")`
   - при ошибке — `add_publication(..., status="failed")`

### Итог в логе

```text
Всего RSS
Новых записей
Опубликовано
Пропущено
Ошибок
```

Повторный запуск не дублирует уже сохранённые URL.

---

## AI Content Pipeline

`src/pipeline/` — пошаговый конвейер обработки контента.

### Схема Pipeline

```text
Collect (RSS)
    │
    ▼
Normalize (HTML / whitespace → Publication)
    │
    ▼
Rewrite (ProviderManager + PromptManager / telegram)
    │   enable_rewrite
    ▼
Title (AI title ≤ 70 chars)
    │   enable_title
    ▼
Summary (AI summary ≤ 200 chars → metadata.summary)
    │   enable_summary
    ▼
Validation (QualityChecker + DuplicateDetector)
    │
    ▼
Publish (Telegram + published_articles)
        enable_publish
```

Ошибка на одном RSS-элементе логируется; конвейер продолжает со следующим.

### Этапы

| Класс | Назначение |
|-------|------------|
| `CollectStage` | получить записи из RSS |
| `NormalizeStage` | очистить HTML и пробелы |
| `RewriteStage` | AI rewrite (`prompts/telegram.txt`) |
| `TitleStage` | AI заголовок (`prompts/title.txt`) |
| `SummaryStage` | AI summary (`prompts/summary.txt`) |
| `ValidationStage` | QualityChecker / дедупликация |
| `PublishStage` | отправка в Telegram + `published_articles` |

Базовый класс: `PipelineStage` (логирует start / end / error).
Оркестратор: `PipelineManager`.

### Конфиг

```json
"enable_rewrite": true,
"enable_title": true,
"enable_summary": true,
"enable_publish": true,
"minimum_quality_score": 70,
"duplicate_threshold": 0.9,
"forbidden_words": []
```

### Запуск

```bash
python src/main.py
```

Логи: консоль + `logs/app.log`.

---

## Quality Control

`src/quality/quality_checker.py` проверяет текст перед публикацией:

- пустой / слишком короткий (<150) / слишком длинный (>4000)
- повторяющиеся предложения и абзацы
- слишком много эмодзи / заглавных букв
- наличие URL / HTML / Markdown
- запрещённые слова (`forbidden_words`)
- процент уникальности текста

Результат — `QualityReport`:

```json
{
  "valid": true,
  "score": 96,
  "duplicates": false,
  "warnings": [],
  "errors": []
}
```

Публикация разрешена только при `valid == true` и `duplicates == false`,
а также `score >= minimum_quality_score`.

---

## Duplicate Detection

`src/quality/duplicate_detector.py` хранит опубликованные материалы в SQLite
(`data/publisher.db`, таблица `published_articles`):

| Поле | Описание |
|------|----------|
| `id` | PRIMARY KEY |
| `title` | заголовок |
| `hash` | hash нормализованного title |
| `content_hash` | hash нормализованного текста |
| `published_at` | ISO-8601 UTC |
| `source` | источник |
| `content` | текст (для similarity) |

Перед публикацией проверяются:

1. точное совпадение `hash`
2. точное совпадение `content_hash`
3. similarity через `difflib.SequenceMatcher` (`duplicate_threshold`, по умолчанию 0.9)

После успешной публикации запись автоматически сохраняется в `published_articles`.

---

## Processor

`src/processor.py` — **единая точка обработки контента**.

Все источники (сейчас RSS, позже другие) проходят через `Processor` и
превращаются в общий объект `Publication`, который уже уходит в паблишеры
(Telegram и будущие платформы).

Сейчас процессор маппит `RSSEntry` → `Publication`, затем вызывает
`ProviderManager.rewrite(publication, prompt=...)`. Конкретный AI-бэкенд
Processor **не выбирает** — этим занимается менеджер с цепочкой fallback.

Можно выбрать шаблон промпта:

```python
processor.rewrite(publication, prompt="telegram")
processor.rewrite(publication, prompt="summary")
processor.process(entry, prompt="seo")
```

AI меняет только `publication.text`. Остальные поля сохраняются.

| Поле `Publication` | Сейчас                         |
|--------------------|--------------------------------|
| `title`            | `entry.title`                  |
| `text`             | `entry.summary` → AI rewrite   |
| `url`              | `entry.url`                    |
| `source`           | `entry.source`                 |
| `published`        | `entry.published`              |
| `tags`             | `[]`                           |
| `image`            | `None`                         |
| `metadata`         | `{}`                           |

### Будущие возможности

Через этот же слой планируются:

- **AI Rewrite** — адаптация текста под канал *(базовая реализация есть)*
- **Summarizer** — краткое содержание
- **Headline Generator** — генерация заголовков
- **SEO** — ключевые слова и метаданные
- **Image Generator** — подбор / генерация обложек
- **Translation** — перевод на другие языки

---

## AI Providers

Каталог `src/providers/` — плагинный слой для AI-бэкендов.

### ProviderManager

`Processor` вызывает:

```python
publication = provider_manager.rewrite(publication, prompt="telegram")
```

`ProviderManager` загружает готовый prompt через `PromptManager` и сам
выбирает первый доступный AI-провайдер. Промпты **не хранятся** в Python-коде.

### Fallback

Порядок попыток:

```text
OpenRouter
    ↓ (ошибка / недоступен)
Hydra
    ↓ (ошибка / недоступен)
HuggingFace
    ↓ (все недоступны)
исходный Publication (конвейер продолжается)
```

Любая ошибка AI логируется. Публикация **не падает**: при полном отказе
AI используется исходный текст из RSS.

```text
RSSEntry
   │
   ▼
Processor  ──► Publication
   │
   ▼
ProviderManager.rewrite(prompt_name)
   │
   ▼
PromptManager.render()  ← prompts/*.txt + {{text}}/{{title}}/...
   │
   ▼
AI providers (OpenRouter → Hydra → HuggingFace)
   │
   ▼
publication.text (только это поле меняется)
   │
   ▼
Telegram / Database
```

### Файлы

| Файл | Назначение |
|------|------------|
| `base_provider.py` | абстрактный `BaseProvider.rewrite(publication, prompt)` |
| `openrouter_provider.py` | OpenRouter |
| `hydra_provider.py` | Hydra AI |
| `huggingface_provider.py` | HuggingFace Inference API |
| `provider_manager.py` | автовыбор + fallback |
| `provider_factory.py` | ручной выбор одного провайдера |
| `prompt_manager.py` | загрузка / кэш / рендер шаблонов |
| `mock_provider.py` | no-op (для тестов) |
| `settings.py` | `ProviderConfig` + OpenAI-compatible helper |

### PromptManager

`src/providers/prompt_manager.py` читает UTF-8 шаблоны из каталога `prompts/`.

Возможности:

- загрузка prompt по имени (`telegram` → `prompts/telegram.txt`)
- кэширование содержимого в памяти
- авто-перечитывание файла при изменении mtime
- подстановка переменных `{{text}}`, `{{title}}`, `{{source}}`, `{{url}}`, `{{date}}`
- `PromptNotFoundError`, если файл отсутствует

Структура:

```text
prompts/
├── telegram.txt
├── dzen.txt
├── vk.txt
├── wordpress.txt
├── summary.txt
├── title.txt
└── seo.txt
```

Пример создания нового prompt:

1. Создайте файл `prompts/my_style.txt`
2. Добавьте инструкции и переменные, например `{{text}}`
3. Вызовите:

```python
processor.rewrite(publication, prompt="my_style")
```

Запуск тестов PromptManager:

```bash
python -m unittest tests.test_prompt_manager -v
```

### Конфиг

Скопируйте пример и заполните ключи локально (файл не коммитится):

```bash
cp config/config.example.json config/config.json
```

Фрагмент `AI_PROVIDERS`:

```json
"ai_provider": "auto",
"AI_PROVIDERS": {
  "openrouter": {
    "enabled": true,
    "api_key": "YOUR_OPENROUTER_API_KEY",
    "base_url": "https://openrouter.ai/api/v1",
    "model": "openai/gpt-4o-mini",
    "timeout": 60
  },
  "hydra": {
    "enabled": true,
    "api_key": "YOUR_HYDRA_API_KEY",
    "base_url": "https://api.hydraai.ru/v1",
    "model": "gpt-4o-mini",
    "timeout": 60
  },
  "huggingface": {
    "enabled": true,
    "api_key": "YOUR_HUGGINGFACE_TOKEN",
    "base_url": "https://api-inference.huggingface.co/models",
    "model": "mistralai/Mistral-7B-Instruct-v0.3",
    "timeout": 90
  }
}
```

Промпт для AI берётся из `prompts/*.txt` через `PromptManager`
(не хардкодится в Python).

---

## Roadmap

### Phase 0 — Foundation

- [x] Repository layout
- [x] Documentation scaffold
- [x] Empty source modules
- [x] License and changelog

### Phase 1 — Core

- [x] Configuration and logging
- [x] Database / storage model
- [x] RSS ingestion
- [x] End-to-end publish pipeline (RSS → DB → Telegram)
- [x] Processor content layer (`Publication`)
- [x] AI provider architecture (`providers/`, `mock`)
- [x] Real AI providers + ProviderManager fallback
- [x] PromptManager + file-based prompt templates
- [x] AI Content Pipeline (`PipelineManager` + stages)
- [x] Quality control & duplicate detection
- [ ] Basic scheduler loop

### Phase 2 — Telegram publisher

- [x] Telegram bot / channel publishing
- [x] Error handling and logging
- [ ] Post formatting helpers
- [ ] Retries / rate-limit backoff

### Phase 3 — Content pipeline

- [ ] Text rewrite module
- [ ] Image preparation module
- [x] Prompt templates in `prompts/`

### Phase 4 — Multi-platform

- [ ] Publisher interface abstraction
- [ ] Дзен adapter
- [ ] VK adapter
- [ ] WordPress adapter

### Phase 5 — Hardening

- [ ] Tests and CI
- [ ] Packaging / Docker
- [ ] Operational docs and examples

---

## Contributing

Contributions are welcome once the core foundation is in place.

1. Fork the repository
2. Create a feature branch
3. Open a pull request with a clear description

Please keep modules focused and avoid mixing publisher logic with ingestion or storage.

---

## License

This project is licensed under the [MIT License](LICENSE).

---

## Acknowledgments

Built as a free, community-friendly automation stack for content publishers
who need a clean, extensible alternative to closed SaaS tools.
