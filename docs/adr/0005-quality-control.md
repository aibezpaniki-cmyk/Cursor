# ADR 0005: Quality Control

## Status

Accepted

## Context

Нужно не публиковать мусор и дубли.

## Decision

`QualityChecker` + `DuplicateDetector` + `QualityReport` на Validation/Publish.

## Consequences

Публикация только при `valid` и `not duplicates`. Возможны ложноположительные similarity-срабатывания — порог настраивается.
