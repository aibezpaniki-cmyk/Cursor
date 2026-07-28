# ADR 0001: Project Architecture

## Status

Accepted

## Context

Нужна расширяемая система автопостинга с несколькими будущими платформами.

## Decision

Слоистая архитектура: Sources → Pipeline → AI Providers → Quality → Publishers → Analytics.

## Consequences

Модули можно развивать независимо. Для крупных изменений требуется новый ADR.
