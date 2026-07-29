# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Fixed

- Reconciler hardening: `reconcile_parts()` repairs stalled `waiting_part` after
  crash between publish and activate; cascade-cancel on terminal prior parts;
  ConnectTimeout/DNS → TransientError, ReadTimeout/mid-send abort →
  SendUncertainError; remove ineffective `try_confirm_sent_message`;
  `total_attempts` / `max_total_attempts` cap for `drain_retries`; progress in
  `notes` not `last_error`; WAL+busy_timeout on all SQLite DBs; analytics
  `stale_waiting_parts`
- Phase 3 split safety: Telegram text is split **before** enqueue (one queue item
  per part with ordered `waiting_part` release + `reply_to_message_id`);
  `send_message` / captions no longer split internally; POST timeout raises
  `SendUncertainError` → queue `unknown` (one retry) then `needs_manual_review`;
  non-retryable failures use queue `failed_permanent` (skipped by `drain_retries`);
  RewriteCache `purge_expired()` on init; ADR `0003-at-least-once-delivery`
- Phase 3 follow-up: HTTPAdapter retries GET-only (no blind POST resend);
  mid-message 429 sleeps and retries the same part; configurable
  `telegram_min_interval_seconds` (default 3.0); ETag/Last-Modified committed
  only after processing (and skipped when a feed still has leftovers);
  deterministic newest-first + round-robin `max_items` selection;
  `failed_permanent` blocks reclaim; RewriteCache key includes model +
  prompt_version + TTL; thread-local RSS sessions; explicit sqlite close

### Added

- Phase 3 network reliability: typed `PublishError` / `AuthError` / `RateLimitError` /
  `TransientError`; Telegram 4096/1024 split, Session+HTTPAdapter retries, ~1 msg/s
  throttle, `message_id`/`chat_id` in publications DB
- RSS via `requests` (timeout, User-Agent, ETag/Last-Modified store, parallel feeds);
  config `max_items_per_run` (default 10), `rss_timeout`, `rss_max_workers`
- LLM budget: SQLite rewrite cache (`sha256(prompt+content)`), `max_input_chars`,
  `max_llm_calls_per_run`; Phase 3 tests (`tests/test_phase3.py`)
- `Publication.dedup_key` separate from original feed `url` (messages keep original link)
- Phase 2 follow-up tests (`tests/test_phase2_followups.py`)
- `taipu.utils.urls.normalize_url` for dedup keys (https, host lower, drop fragment/utm/yclid/fbclid/gclid, trailing slash)
- Database claim API: `begin_publication` (`in_flight`) / `finalize_publication` (`published`|`failed`)
- Phase 2 regression tests (`tests/test_phase2.py`) for provider wiring, secret masking, fail-closed dedup, in_flight publish, URL normalize
- `resolve_project_root()`: `TAIPU_HOME` → CWD `config/config.json` walk → `__file__` fallback only with `pyproject.toml`
- CLI `--config PATH` for explicit config file
- `docs/typing-debt.md` — schedule for clearing mypy `ignore_errors`
- Packaging: `pyproject.toml` for installable package `taipu` (src-layout, Python >=3.11)
- Console script entry point: `tap = taipu.main:main`
- Dev extras / `requirements-dev.txt` and pinned `constraints.txt`
- GitHub Actions CI (Python 3.11/3.12): ruff → mypy → pytest --cov, plus Config parse job for `config/config.example.json`
- `taipu.paths.PROJECT_ROOT` and `taipu.clients` package
- Packaging smoke tests (`tests/test_packaging.py`)

### Changed

- Renamed import package `tap` → `taipu`; distribution `telegram-ai-publisher`;
  console script `taipu` (alias `tap` deprecated due to tappy collision);
  env `TAIPU_HOME` (`TAP_HOME` deprecated fallback). See `docs/adr/0002-package-name.md`.
- `RetryManager` retries only retryable failures; Telegram client raises typed errors
  instead of returning `False`
- Atomic `begin_publication` via `INSERT ... ON CONFLICT DO UPDATE`
- Lazy `resolve_project_root()` in Database/logger/managers (import no longer resolves root)
- Finalize-after-send wrapped in try with recovery; `--cov-fail-under=65`
- `ProviderManager` honors `config.ai_provider` (`auto` = chain; otherwise single provider); `MockProvider` is deterministic offline rewrite
- Removed unimplemented `gemini` from `ALLOWED_AI_MODES` / factory
- Secret masking is prefix-only (`abcd…`); startup config dump logged at DEBUG
- `Database.is_published` is fail-closed (re-raises `sqlite3.Error`)
- Publish path claims `in_flight` before send; success → `published`, failure → `failed` (retryable)
- Renamed Content Studio `ctr_forecast` → `ctr_heuristic_score` (heuristic without training data)
- Cleared mypy `ignore_errors` for Phase 2 modules (`taipu.config`, `taipu.database`, `taipu.providers.*`, `taipu.utils.*`)
- Cleared mypy for Phase 3: `taipu.errors`, `taipu.rss`, core publishers, pipeline collect/publish/base/manager
- CI: `ruff format --check src tests` and pytest `--cov-fail-under=60`
- Relocated sources from `src/` to `src/taipu/` with absolute imports (`from taipu...`)
- Renamed `telegram.py` → `taipu/clients/telegram_client.py` to avoid shadowing `telegram` (python-telegram-bot)
- Removed all `sys.path.insert` hacks from `main` and tests
- `Config(..., allow_placeholders=True)` so example config can be validated in CI without weakening production placeholder checks

### Added (foundation)

- Initial project foundation and directory structure
- Empty source modules under `src/`
- Project documentation (`README.md`)
- Minimal dependency list (`requirements.txt`)
- MIT license
- `.gitignore` for Python and runtime artifacts
- `Config` loader with JSON validation (`src/config.py`)
- Shared logger writing to console and `logs/app.log` (`src/logger.py`)
- Working `TelegramPublisher` via official Bot API + `requests` (`src/telegram.py`)
- Entry point with healthcheck and test post (`src/main.py`)
- Example config: `config/config.example.json`
- README section: Telegram Bot setup and run instructions
- SQLite `Database` storage (`src/database.py`, `data/publisher.db`)
- Auto-create `publications` table on first run
- README section: database layout and file location
- RSS reader with multi-feed support (`src/rss.py`, `feedparser`)
- `RSS_FEEDS` in config example and loader
- README section: RSS setup and supported formats
- End-to-end publish pipeline in `src/main.py` (RSS → dedup → Telegram → DB)
- README section: first full publish cycle
- Content `Processor` layer (`src/processor.py`) mapping RSSEntry → Publication
- README section: Processor and future processing capabilities
- AI provider architecture under `src/providers/` (`BaseProvider`, `MockProvider`, `ProviderFactory`)
- Config key `ai_provider` (default `mock`)
- README section: AI Providers
- Real AI providers: OpenRouter, Hydra, HuggingFace
- `ProviderManager` automatic fallback chain
- Multi-provider settings in `config/config.example.json` (`AI_PROVIDERS`)
- README sections: ProviderManager and Fallback
- `PromptManager` with file-based templates, cache, and auto-reload
- Prompt templates under `prompts/` (telegram, dzen, vk, wordpress, summary, title, seo)
- Processor / ProviderManager accept `prompt=` template name
- Unit tests: `tests/test_prompt_manager.py`
- AI Content Pipeline under `src/pipeline/` with staged processing
- Pipeline flags: `enable_rewrite`, `enable_title`, `enable_summary`, `enable_publish`
- README section: AI Content Pipeline schema
- Quality control package (`src/quality/`)
- SQLite table `published_articles` for hash / content_hash / similarity dedup
- Config: `minimum_quality_score`, `duplicate_threshold`, `forbidden_words`
- README sections: Quality Control and Duplicate Detection
- Analytics package (`src/analytics/`) with publication history memory
- TopicDetector, StyleAnalyzer, Statistics, Recommendations
- Auto-updated `analytics/report.json` after each run
- CLI: `python src/main.py --stats`
- README sections: Analytics / AI Memory / Statistics
- Knowledge Base under `knowledge/` for developers and AI agents
- Docs guides under `docs/` and ADRs under `docs/adr/`
- Examples, best practices, and templates for extending the system
- Multi-Agent System under `src/agents/` (`BaseAgent`, specialized agents, `AgentManager`)
- `AgentResult` / `AgentReport` dataclasses and `logs/agents.log`
- CLI flag `--agents` (Pipeline remains the default path)
- README / docs / knowledge: Multi-Agent Architecture
- Multi Parser Layer under `src/parsers/` (`ParserManager`, Firecrawl / ScrapeCreators / HTML)
- Unified `ParsedArticle`, URL disk cache in `cache/`, `ResearchManager` facade
- Config sections: `FIRECRAWL`, `SCRAPECREATORS`, `HTML`
- README / docs / knowledge: Parser Layer
- Long-term Memory & Knowledge Graph under `src/memory/` (`MemoryManager`, `memory.db`)
- `MemoryAgent` in AgentManager between Research and Rewrite
- Analytics section `memory`; logs: `logs/memory.log`
- README / knowledge: Long-Term Memory and Knowledge Graph
- Multi-platform publishing under `src/publishers/` (`PublisherManager`, queue.db, RetryManager)
- Adapters: Telegram (existing), WordPress, Dzen stub, VK, Webhook
- Analytics section `platforms`; README / knowledge publisher docs
- Config: `PUBLISHERS`, `publish_max_attempts`, `publish_retry_base_delay`
- Social Media Publishing under `src/publishers/social/`
- `SocialMediaManager` (format / length / hashtags / images / API routing)
- Adapters: Instagram, Facebook, Threads, X/Twitter, LinkedIn, YouTube Community
- Analytics section `platforms.social`
- Instagram: Single Image, Carousel, Caption, Alt Text, Hashtags, Reels interface
- AI Content Studio under `src/content_studio/` (`ContentManager`)
- Platform / style / headline / hashtag / CTA / image prompt / SEO / quality / calendar modules
- Analytics section `content_studio` (CTR forecast, headline/CTA scores, recommendations)
- Config: `enable_content_studio`, `CONTENT_STUDIO`

## [0.1.0] - TBD

- First public scaffold release (planned)
