# ADR 0007: Multi-Agent System alongside Pipeline

## Status

Accepted

## Context

Интеллектуальную обработку удобно делить между специализированными агентами
(research, rewrite, SEO, quality, publish, analytics), сохраняя существующий
`PipelineManager` как стабильный путь по умолчанию.

## Decision

- Добавить пакет `src/agents/` с `BaseAgent`, `AgentManager`, `AgentResult`, `AgentReport`.
- Цепочка агентов параллельна Pipeline и включается флагом `--agents`.
- Агенты переиспользуют `ProviderManager`, `QualityChecker`, `PublishStage`, Analytics.
- Ошибка одного агента не останавливает весь прогон (когда это возможно).
- Тайминги пишутся в `logs/agents.log`.

## Consequences

- Два оркестратора: Pipeline (default) и Agents (`--agents`).
- Общий код стадий/сервисов не дублируется без необходимости.
- Публичные API Telegram / RSS / Database не меняются.
