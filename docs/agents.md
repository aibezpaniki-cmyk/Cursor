# Multi-Agent Architecture

См. также: [../knowledge/agents/README.md](../knowledge/agents/README.md)

## Обзор

Пакет `src/agents/` добавляет multi-agent оркестрацию **поверх** существующего Pipeline, не ломая его.

```bash
python src/main.py          # PipelineManager (по умолчанию)
python src/main.py --agents # AgentManager
```

## AgentManager

```mermaid
flowchart TD
  RSS[RSS Collect] --> N[Normalize]
  N --> R[ResearchAgent]
  R --> M[MemoryAgent]
  M --> W[RewriteAgent]
  W --> T[TitleAgent]
  T --> S[SummaryAgent]
  S --> SEO[SEOAgent]
  SEO --> Q[QualityAgent]
  Q -->|ok| P[PublisherAgent]
  Q -->|soft abort| A[AnalyticsAgent]
  P --> A
  A --> REP[AgentReport + analytics/report.json]
```

## Отчётность

- `AgentResult` — success / data / duration / error
- `AgentReport` — агрегация по цепочке и по batch
- Лог: `logs/agents.log`
