# Troubleshooting

| Симптом | Что проверить |
|---------|---------------|
| Config error | `config/config.json` существует и валиден |
| Unauthorized Telegram | `BOT_TOKEN`, права бота в канале |
| Channel unreachable | `CHANNEL_ID`, bot is admin |
| AI не отвечает | ключи/`base_url`/`model`, сеть, fallback logs |
| Prompt not found | файл в `prompts/<name>.txt` |
| Все skipped | duplicates / already published |
| Низкий score | длина текста, HTML, forbidden_words |

Логи: `logs/app.log`.
