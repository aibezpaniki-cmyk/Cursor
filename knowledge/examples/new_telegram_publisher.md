# Пример: новый Telegram Publisher

Базовый publisher уже есть: `src/telegram.py`.

Для альтернативного адаптера сохраняйте тот же контракт методов:

- `send_message(text) -> bool`
- `send_photo(path, caption) -> bool`
- `send_photo_url(url, caption) -> bool`
- `healthcheck() -> bool`

Затем передайте экземпляр в `PipelineContext.publisher`.

Не ломайте существующий `TelegramPublisher`, если изменение не согласовано ADR.
