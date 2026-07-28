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

### Available now (Telegram)

- JSON configuration with required-field validation
- Unified logging (console + `logs/app.log`)
- SQLite publication storage (`data/publisher.db`)
- Publish text messages via official Telegram Bot API
- Publish photos from a local file or public URL
- Publisher healthcheck (`getMe` + channel access)

### Planned next

- RSS / feed ingestion
- Deduplication and local storage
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
├── prompts/                # Prompt templates for rewrite / generation
├── src/
│   ├── main.py             # Application entry point
│   ├── config.py           # Configuration loading
│   ├── logger.py           # Logging setup
│   ├── database.py         # Persistence layer
│   ├── rss.py              # RSS / feed ingestion
│   ├── telegram.py         # Telegram publisher adapter
│   ├── rewrite.py          # Text rewriting
│   ├── image.py            # Image preparation
│   ├── scheduler.py        # Scheduling / orchestration
│   └── utils.py            # Shared helpers
└── tests/                  # Automated tests
```

---

## Requirements

- Python 3.11+ (recommended)
- Dependencies: see `requirements.txt` (`requests` only)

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
  "LOG_LEVEL": "INFO"
}
```

Файл `config/config.json` не коммитится (секреты).

### 4. Запустить проект

```bash
python src/main.py
```

При успешном запуске:

1. Выполняется `healthcheck()` (токен + доступ к каналу)
2. В канал уходит тестовое сообщение:

```text
🍽️
Тест публикации.
Если вы видите этот текст —
Telegram Publisher работает.
```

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
| `status`       | TEXT    | Статус (например, `published`, `failed`)      |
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

## Roadmap

### Phase 0 — Foundation

- [x] Repository layout
- [x] Documentation scaffold
- [x] Empty source modules
- [x] License and changelog

### Phase 1 — Core

- [x] Configuration and logging
- [x] Database / storage model
- [ ] RSS ingestion and deduplication
- [ ] Basic scheduler loop

### Phase 2 — Telegram publisher

- [x] Telegram bot / channel publishing
- [x] Error handling and logging
- [ ] Post formatting helpers
- [ ] Retries / rate-limit backoff

### Phase 3 — Content pipeline

- [ ] Text rewrite module
- [ ] Image preparation module
- [ ] Prompt templates in `prompts/`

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
