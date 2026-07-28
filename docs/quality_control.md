# Quality Control

Проверки перед публикацией.

## Диаграмма

```mermaid
flowchart TD
  Pub[Publication] --> QC[QualityChecker]
  QC --> Len[Length / empty]
  QC --> Rep[Repeated blocks]
  QC --> Style[Emoji / CAPS / URL / HTML / MD]
  QC --> Words[Forbidden words]
  QC --> Uniq[Uniqueness]
  QC --> DD[DuplicateDetector]
  DD --> Hash[title hash / content_hash]
  DD --> Sim[SequenceMatcher > threshold]
  QC --> Report[QualityReport]
  Report -->|valid and not duplicates| Allow[Publish allowed]
  Report -->|else| Block[Skip / reject]
```

## QualityReport

```json
{
  "valid": true,
  "score": 96,
  "duplicates": false,
  "warnings": [],
  "errors": []
}
```

Knowledge: [../knowledge/quality/README.md](../knowledge/quality/README.md)
