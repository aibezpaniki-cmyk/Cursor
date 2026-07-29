# Package naming: telegram-ai-publisher / taipu

## Status

Accepted

## Context

The original import package name `tap` collides with the widely used
**tappy / pytest-tap** distribution, which also exposes:

- an importable top-level package named `tap`
- a console script named `tap`

Installing both tools in one environment produces ambiguous imports and a
shadowed console entry point — the same class of bug we already fixed by
moving `telegram.py` to `taipu.clients.telegram_client`.

PyPI check (2026-07): `telegram-ai-publisher` and `taipu` were free; `tap`
is occupied.

## Decision

| Role | Name |
|------|------|
| Distribution (PyPI) | `telegram-ai-publisher` |
| Import package | `taipu` |
| Primary console script | `taipu` |
| Env var | `TAIPU_HOME` (`TAP_HOME` kept as deprecated fallback) |

A secondary console-script alias `tap → taipu.main:main` may remain for
muscle memory, but README must warn that **tappy also installs `tap`**.

## Consequences

- All imports use `from taipu...`
- CI / coverage use `--cov=taipu`
- Operators migrate `TAP_HOME` → `TAIPU_HOME`
- No behavioral changes in this rename PR
