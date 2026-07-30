# ADR 0004: Prompt Manager

## Status

Accepted

## Context

Промпты меняются чаще кода.

## Decision

Файлы `prompts/*.txt` + `PromptManager` (cache/reload/render).

## Consequences

Нет хардкода промптов в провайдерах. Ошибки отсутствия файла явные.
