# Database

SQLite file: `data/publisher.db`

## Диаграмма

```mermaid
erDiagram
  publications {
    int id PK
    text source
    text title
    text url UK
    text published_at
    text status
    text notes
  }
  published_articles {
    int id PK
    text title
    text hash
    text content_hash
    text published_at
    text source
    text content
  }
  publication_history {
    int id PK
    text source
    text title
    text summary
    text content
    text published_at
    text provider
    text model
    real quality_score
    real duplicate_score
    real rewrite_time
    text topic
  }
```

Knowledge: [../knowledge/sqlite/README.md](../knowledge/sqlite/README.md)
