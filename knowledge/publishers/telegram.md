# Telegram Publisher

Адаптер `publishers.telegram_publisher.TelegramPlatformPublisher`.

Оборачивает существующий `src/telegram.py` (`TelegramPublisher`) без изменения его API.

Конфиг:

```json
"telegram": { "enabled": true, "timeout": 30 }
```

По умолчанию берёт `BOT_TOKEN` / `CHANNEL_ID` из корня config.
