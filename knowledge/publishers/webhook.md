# Webhook Publisher

`WebhookPublisher` отправляет JSON на произвольный URL.

Подходит для n8n / Make / Zapier / custom automations.

```json
"webhook": {
  "enabled": true,
  "url": "https://hooks.example.com/telegram-ai-publisher",
  "timeout": 30
}
```

Payload включает `title`, `text`, `summary`, `url`, `source`, `tags`, `metadata`.
