# Python

Соглашения кодовой базы.

## Стек

- Python 3.11+
- stdlib: `sqlite3`, `logging`, `pathlib`, `dataclasses`, `abc`, `argparse`
- deps: `requests`, `feedparser`

## Правила

- type hints обязательны
- без `print()` в runtime-коде (логгер)
- относительные пути от корня проекта
- не менять публичные API стабильных модулей без ADR

См. [../best_practices/code_style.md](../best_practices/code_style.md)
