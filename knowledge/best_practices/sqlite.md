# SQLite

- Один файл БД: `data/publisher.db`
- Всегда `CREATE TABLE IF NOT EXISTS`
- Контекстные менеджеры для connection
- Не коммитьте `data/*.db`
- Для новых сущностей предпочитайте отдельную таблицу + initialize()
