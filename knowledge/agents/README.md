# Multi-Agent Architecture

Специализированные AI-агенты в `src/agents/` — **параллельный** оркестрационный слой.

Классический `PipelineManager` **не заменяется** и остаётся путём по умолчанию.

## Запуск

```bash
python src/main.py --agents
```

Логи агентов: `logs/agents.log` (плюс общий `logs/app.log`).

## Поток обработки

```text
RSS
 ↓
ResearchAgent
 ↓
MemoryAgent
 ↓
RewriteAgent
 ↓
TitleAgent
 ↓
SummaryAgent
 ↓
SEOAgent
 ↓
QualityAgent
 ↓
PublisherAgent
 ↓
AnalyticsAgent
```

## Контракт агента

Каждый агент наследует `BaseAgent` и реализует:

| Метод | Назначение |
|-------|------------|
| `run(context)` | основная работа |
| `validate(context)` | можно ли запускать |
| `report()` | последний `AgentResult` |

## AgentManager

`AgentManager`:

- запускает агентов по цепочке;
- передаёт `AgentContext` / `last_result` следующему;
- собирает `AgentReport`;
- логирует время каждого агента в `logs/agents.log`;
- **не останавливает** весь процесс при ошибке одного агента (ошибка → `AgentResult(success=False)`, цепочка продолжается).

Quality rejection → soft abort: `PublisherAgent` пропускается, `AnalyticsAgent` всё равно выполняется.

## Переиспользование существующего кода

| Агент | Использует |
|-------|------------|
| ResearchAgent | `TopicDetector` |
| Rewrite / Title / Summary | `ProviderManager` + `PromptManager` |
| SEOAgent | prompt `seo` + slug/keywords |
| QualityAgent | `QualityChecker` |
| PublisherAgent | `PublishStage` |
| AnalyticsAgent | буфер статистики + `AnalyticsService.update_report` |

## Типы

- `AgentResult` — результат одного агента
- `AgentReport` — агрегированный отчёт прогона
- `AgentContext` — общий mutable state (совместим по полям с Pipeline)
