# Decision: File-based prompts

## Status

Accepted

## Context

Промпты часто меняются без изменения Python-кода.

## Decision

Хранить шаблоны в `prompts/*.txt`, загружать через `PromptManager` с кэшем и reload по mtime.

## Consequences

+ Быстрые правки текста  
+ Единая точка для всех провайдеров  
- Нужна валидация существования файла
