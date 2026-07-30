# Typing debt — modules currently under ``ignore_errors = true`` in pyproject.toml.

Rule: when a phase edits a module, that module **must** leave the ignore list
in the same phase (and pass ``mypy`` under the project defaults / strict where
applicable).

| Module | Phase to clear ``ignore_errors`` | Notes |
|--------|----------------------------------|-------|
| `taipu.config` | **2** (cleared) | Secret masking, ai_provider validation |
| `taipu.database` | **2** (cleared) | Fail-closed `is_published`, `in_flight` status |
| `taipu.providers.*` | **2** (cleared) | `ai_provider` wiring, MockProvider; Phase 3 adds rewrite cache |
| `taipu.utils` / `taipu.utils.urls` | **2** (cleared, strict) | `normalize_url` |
| `taipu.clients.*` | 1 (done) | Strict already |
| `taipu.paths` | 1 (done) | Strict already |
| `taipu.errors` | **3** (cleared, strict) | Typed publish errors |
| `taipu.rss` | **3** (cleared, strict) | requests + ETag + parallel |
| `taipu.publishers.base_publisher` | **3** (cleared) | `retryable` / `message_id` fields |
| `taipu.publishers.retry_manager` | **3** (cleared) | Retry only retryable errors |
| `taipu.publishers.telegram_publisher` | **3** (cleared) | Typed errors + SendResult |
| `taipu.publishers.publisher_manager` | **3** (cleared) | Propagate PublishError |
| `taipu.pipeline.base` / `collect` / `publish` / `manager` | **3** (cleared) | max_items, message_id finalize |
| `taipu.logger` | 5 | RotatingFileHandler / single setup point |
| `taipu.main` | 5 | `Services` dataclass, CLI modes |
| `taipu.pipeline.normalize` / rewrite / title / summary / validation | 4–5 | Remaining pipeline stages |
| `taipu.publishers.social.*` / legacy platform adapters | later | Social / WP / VK / Dzen |
| `taipu.quality.*` | 4 | SimHash dedup |
| `taipu.parsers.*` | later | Network reliability adjacent |
| `taipu.memory.*` | later | Not in current phase plan |
| `taipu.agents.*` | later | Not in current phase plan |
| `taipu.analytics.*` | later | Content Studio metrics deferred |
| `taipu.content_studio.*` | later | `ctr_heuristic_score` rename only if touched |
| `taipu.processor` | later | |
| `taipu.image` / `taipu.rewrite` / `taipu.scheduler` | later | Empty stubs |

Phase 2 removed ignore for: `taipu.config`, `taipu.database`, `taipu.providers`,
`taipu.providers.*`; `taipu.utils` / `taipu.utils.urls` are under strict mypy.

Phase 3 removed ignore for: `taipu.errors`, `taipu.rss` (strict), core publishers
(`base_publisher`, `retry_manager`, `telegram_publisher`, `publisher_manager`),
and pipeline `base` / `collect` / `publish` / `manager`.
