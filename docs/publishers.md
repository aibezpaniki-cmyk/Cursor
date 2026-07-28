# Multi-Platform Publishing

См. [../knowledge/publishers/README.md](../knowledge/publishers/README.md)

```mermaid
flowchart TD
  Ready[Ready Publication] --> PM[PublisherManager]
  PM --> Q[(queue.db)]
  Q --> TG[Telegram]
  Q --> WP[WordPress]
  Q --> DZ[Dzen]
  Q --> VK[VK]
  Q --> WH[Webhook]
  TG --> PR[PublicationResult]
  WP --> PR
  DZ --> PR
  VK --> PR
  WH --> PR
  PR --> AN[Analytics Platforms]
```

Queue states: pending → processing → published | retry | failed.
