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

## Platforms / Social

Раздел `platforms` в `analytics/report.json` включает:

- `success_rate` / `avg_duration` по всем платформам очереди
- `social` — срез по Instagram, Facebook, Threads, Twitter, LinkedIn, YouTube Community
  (`published`, `failed`, `pending`, `retry`, `processing`, `avg_duration`, `success_rate`)

## Content Studio

Раздел `content_studio`:

- `ctr_heuristic_score` — прогноз CTR лучших заголовков
- `headline_score` / `cta_score`
- `packages` / `versions`
- `recommendations` — советы по улучшению

