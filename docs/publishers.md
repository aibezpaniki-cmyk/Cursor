# Multi-Platform Publishing

См. [../knowledge/publishers/README.md](../knowledge/publishers/README.md)

```mermaid
flowchart TD
  Ready[Ready Publication] --> PM[PublisherManager]
  PM --> SM[SocialMediaManager]
  PM --> Q[(queue.db)]
  Q --> TG[Telegram]
  Q --> WP[WordPress]
  Q --> DZ[Dzen]
  Q --> VK[VK]
  Q --> WH[Webhook]
  SM --> IG[Instagram]
  SM --> FB[Facebook]
  SM --> TH[Threads]
  SM --> X[X Twitter]
  SM --> LI[LinkedIn]
  SM --> YT[YouTube Community]
  TG --> PR[PublicationResult]
  WP --> PR
  DZ --> PR
  VK --> PR
  WH --> PR
  IG --> PR
  FB --> PR
  TH --> PR
  X --> PR
  LI --> PR
  YT --> PR
  PR --> AN[Analytics Platforms + Social]
```

Queue states: pending → processing → published | retry | failed.

Social adaptation (format, length, hashtags, images) runs through `SocialMediaManager`
before the matching API adapter is called.
