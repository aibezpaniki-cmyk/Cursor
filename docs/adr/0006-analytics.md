# ADR 0006: Analytics

## Status

Accepted

## Context

Нужна память о публикациях и рекомендации по качеству системы.

## Decision

`PublicationHistory` + Statistics/Topic/Style/Recommendations + `analytics/report.json` + `--stats`.

## Consequences

Появляется AI Memory в SQLite и операционный отчёт после каждого запуска.
