# Architecture

Модульная, расширяемая система автопостинга.

## Поток данных

```mermaid
flowchart TD
  RSS[RSSReader] --> Collect[CollectStage]
  Collect --> Normalize[NormalizeStage]
  Normalize --> Rewrite[RewriteStage]
  Rewrite --> Title[TitleStage]
  Title --> Summary[SummaryStage]
  Summary --> Validation[ValidationStage]
  Validation --> Publish[PublishStage]
  Rewrite --> PM[ProviderManager]
  PM --> Prompt[PromptManager]
  Validation --> QC[QualityChecker]
  QC --> Dup[DuplicateDetector]
  Publish --> TG[TelegramPublisher]
  Publish --> DB[(SQLite)]
  Publish --> Hist[PublicationHistory]
  Hist --> Analytics[Analytics / report.json]
```

## Слои

1. **Sources** — `src/rss.py`
2. **Pipeline** — `src/pipeline/`
3. **AI** — `src/providers/`, `prompts/`
4. **Quality** — `src/quality/`
5. **Publishers** — `src/telegram.py`
6. **Memory/Analytics** — `src/analytics/`
7. **Config/Logging** — `src/config.py`, `src/logger.py`

## Принципы

- Один модуль — одна ответственность
- Расширение через адаптеры, не через правку ядра
- Секреты только в `config/config.json` (gitignore)
- Относительные пути через `pathlib`

Подробнее: [../../docs/architecture.md](../../docs/architecture.md)
