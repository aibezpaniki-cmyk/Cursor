# Architecture

Подробное описание архитектуры **telegram-ai-publisher**.

Сжатая версия: [../knowledge/architecture/README.md](../knowledge/architecture/README.md)

## Общая архитектура

```mermaid
flowchart TB
  subgraph Sources
    RSS[RSSReader]
  end
  subgraph Core
    Pipe[PipelineManager]
    Proc[Processor]
  end
  subgraph AI
    PMgr[ProviderManager]
    Prompt[PromptManager]
    OR[OpenRouter]
    HY[Hydra]
    HF[HuggingFace]
  end
  subgraph Quality
    QC[QualityChecker]
    DD[DuplicateDetector]
  end
  subgraph Output
    TG[TelegramPublisher]
    DB[(SQLite)]
    AN[Analytics]
  end
  RSS --> Pipe
  Pipe --> Proc
  Proc --> PMgr
  PMgr --> Prompt
  PMgr --> OR
  PMgr --> HY
  PMgr --> HF
  Pipe --> QC
  QC --> DD
  Pipe --> TG
  Pipe --> DB
  Pipe --> AN
```

## Multi-Agent слой

Параллельная оркестрация: [agents.md](agents.md). Pipeline остаётся путём по умолчанию; `python src/main.py --agents` включает `AgentManager`.

## Ключевые инварианты

1. Расширяемость через адаптеры.
2. Отказ AI не останавливает конвейер.
3. Публикация только после Quality + Dedup.
4. Секреты вне git.
5. Multi-agent слой не ломает публичные API Pipeline.

См. также: [pipeline.md](pipeline.md), [providers.md](providers.md), [agents.md](agents.md), [project_tree.md](project_tree.md)
