# Code Style

- Python 3.11+, `from __future__ import annotations`
- type hints на публичных методах
- docstrings для модулей/классов
- logging вместо `print()`
- `pathlib.Path` вместо строковых путей
- dataclasses для DTO (`Publication`, `QualityReport`, …)
- не смешивать publisher-логику с ingestion/storage
