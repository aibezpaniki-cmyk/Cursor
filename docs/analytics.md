# Analytics

AI Memory и статистика.

## Диаграмма

```mermaid
flowchart TD
  Publish[PublishStage success] --> Hist[PublicationHistory]
  Hist --> Stats[Statistics]
  Stats --> Topics[TopicDetector]
  Stats --> Style[StyleAnalyzer]
  Stats --> Recs[Recommendations]
  Recs --> Report[analytics/report.json]
  CLI[main.py --stats] --> Report
  CLI --> Log[Logger summary]
```

## Команды

```bash
python src/main.py
python src/main.py --stats
```

Knowledge: [../knowledge/analytics/README.md](../knowledge/analytics/README.md)
