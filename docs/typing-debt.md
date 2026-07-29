# Typing debt — modules currently under ``ignore_errors = true`` in pyproject.toml.

Rule: when a phase edits a module, that module **must** leave the ignore list
in the same phase (and pass ``mypy`` under the project defaults / strict where
applicable).

| Module | Phase to clear ``ignore_errors`` | Notes |
|--------|----------------------------------|-------|
| `tap.config` | **2** (cleared) | Secret masking, ai_provider validation |
| `tap.database` | **2** (cleared) | Fail-closed `is_published`, `in_flight` status |
| `tap.providers.*` | **2** (cleared) | `ai_provider` wiring, MockProvider |
| `tap.utils` / `tap.utils.urls` | **2** (cleared, strict) | `normalize_url` |
| `tap.clients.*` | 1 (done) | Strict already |
| `tap.paths` | 1 (done) | Strict already |
| `tap.logger` | 5 | RotatingFileHandler / single setup point |
| `tap.main` | 5 | `Services` dataclass, CLI modes |
| `tap.rss` | 3 | Conditional fetch, timeouts |
| `tap.pipeline.*` | 3–5 | Publish idempotency starts in 2 (`publish.py` may clear early) |
| `tap.publishers.*` | 3 | Typed errors / retries |
| `tap.quality.*` | 4 | SimHash dedup |
| `tap.parsers.*` | 3+ | Network reliability adjacent |
| `tap.memory.*` | later | Not in current phase plan |
| `tap.agents.*` | later | Not in current phase plan |
| `tap.analytics.*` | later | Content Studio metrics deferred |
| `tap.content_studio.*` | later | `ctr_heuristic_score` rename only if touched |
| `tap.processor` | later | |
| `tap.image` / `tap.rewrite` / `tap.scheduler` | later | Empty stubs |

Phase 2 removed ignore for: `tap.config`, `tap.database`, `tap.providers`,
`tap.providers.*`; `tap.utils` / `tap.utils.urls` are under strict mypy.
