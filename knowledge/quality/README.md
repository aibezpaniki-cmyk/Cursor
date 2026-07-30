# Quality

Перед публикацией контент проходит Quality Control.

## Модули

- `QualityChecker` → `QualityReport`
- `DuplicateDetector` → таблица `published_articles`
- `similarity.py` → `difflib.SequenceMatcher`

## Правила публикации

Публиковать только если:

- `valid == true`
- `duplicates == false`
- `score >= minimum_quality_score`

Документ: [../../docs/quality_control.md](../../docs/quality_control.md)
