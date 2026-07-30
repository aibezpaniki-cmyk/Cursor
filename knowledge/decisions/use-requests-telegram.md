# Decision: Telegram via official Bot API + requests

## Status

Accepted

## Context

Нужен бесплатный и простой publisher без тяжёлых фреймворков.

## Decision

Использовать `requests` и официальный Telegram Bot API. Не использовать aiogram / python-telegram-bot.

## Consequences

+ Малый dependency footprint  
+ Прозрачные HTTP-вызовы  
- Нет встроенного long-polling/FSM (пока не требуется)
