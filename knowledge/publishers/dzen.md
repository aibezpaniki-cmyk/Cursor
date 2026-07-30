# Dzen Publisher

`DzenPublisher` — подготовленный интерфейс/абстракция.

Официальный публичный write API ограничен, поэтому адаптер:

- сохраняет стабильный контракт `BasePublisher.publish()`;
- требует `endpoint` + `api_token` для реального транспорта;
- иначе возвращает понятную ошибку конфигурации.

```json
"dzen": {
  "enabled": false,
  "channel_id": "",
  "api_token": "",
  "endpoint": "",
  "timeout": 30
}
```
