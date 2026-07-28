# telegram-ai-publisher

**Fully free, extensible system for automated content publishing.**

`telegram-ai-publisher` is an open-source project aimed at building a complete,
cost-free pipeline for collecting, preparing, and publishing content.
The first target platform is **Telegram**. The architecture is designed so that
additional publishers can be added later without rewriting the core.

> Status: **foundation stage** — project layout and documentation only.
> Business logic is intentionally not implemented yet.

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

### Planned for Telegram (first platform)

- RSS / feed ingestion
- Deduplication and local storage
- AI-assisted text rewriting (via free/local providers where possible)
- Image preparation for posts
- Scheduled publishing to Telegram channels
- Structured logging and configuration

### Planned multi-platform support

| Platform   | Status        |
|------------|---------------|
| Telegram   | In progress   |
| Дзен       | Planned       |
| VK         | Planned       |
| WordPress  | Planned      |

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
├── data/                   # Runtime / persistent data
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
- See `requirements.txt` (kept minimal at this stage)

---

## Installation

```bash
git clone https://github.com/<org>/telegram-ai-publisher.git
cd telegram-ai-publisher

python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate

pip install -r requirements.txt
```

Configuration and runtime usage will be documented once the core modules are implemented.

---

## Roadmap

### Phase 0 — Foundation (current)

- [x] Repository layout
- [x] Documentation scaffold
- [x] Empty source modules
- [x] License and changelog

### Phase 1 — Core

- [ ] Configuration and logging
- [ ] Database / storage model
- [ ] RSS ingestion and deduplication
- [ ] Basic scheduler loop

### Phase 2 — Telegram publisher

- [ ] Telegram bot / channel publishing
- [ ] Post formatting
- [ ] Error handling and retries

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
