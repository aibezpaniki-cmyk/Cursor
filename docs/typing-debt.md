# Typing debt — modules currently under ``ignore_errors = true`` in pyproject.toml.

Rule: when a phase edits a module, that module **must** leave the ignore list
in the same phase (and pass ``mypy`` under the project defaults / strict where
applicable).

| Module | Phase to clear ``ignore_errors`` | Notes |
|--------|----------------------------------|-------|
| `taipu.config` | **2** (cleared) | Secret masking, ai_provider validation |
| `taipu.database` | **2** (cleared) | Fail-closed `is_published`, `in_flight` status |
| `taipu.providers.*` | **2** (cleared) | `ai_provider` wiring, MockProvider |
| `taipu.utils` / `taipu.utils.urls` | **2** (cleared, strict) | `normalize_url` |
| `taipu.clients.*` | 1 (done) | Strict already |
| `taipu.paths` | 1 (done) | Strict already |
| `taipu.logger` | 5 | RotatingFileHandler / single setup point |
| `taipu.main` | 5 | `Services` dataclass, CLI modes |
| `taipu.rss` | 3 | Conditional fetch, timeouts |
| `taipu.pipeline.*` | 3–5 | Publish idempotency starts in 2 (`publish.py` may clear early) |
| `taipu.publishers.*` | 3 | Typed errors / retries |
| `taipu.quality.*` | 4 | SimHash dedup |
| `taipu.parsers.*` | 3+ | Network reliability adjacent |
| `taipu.memory.*` | later | Not in current phase plan |
| `taipu.agents.*` | later | Not in current phase plan |
| `taipu.analytics.*` | later | Content Studio metrics deferred |
| `taipu.content_studio.*` | later | `ctr_heuristic_score` rename only if touched |
| `taipu.processor` | later | |
| `taipu.image` / `taipu.rewrite` / `taipu.scheduler` | later | Empty stubs |

Phase 2 removed ignore for: `taipu.config`, `taipu.database`, `taipu.providers`,
`taipu.providers.*`; `taipu.utils` / `taipu.utils.urls` are under strict mypy.
