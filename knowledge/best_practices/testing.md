# Testing

- Unit-тесты рядом в `tests/`
- Для PromptManager уже есть `tests/test_prompt_manager.py`
- Мокайте HTTP/Telegram в интеграционных проверках
- Не требуйте реальных API keys в CI
- Запуск: `python -m unittest tests.test_prompt_manager -v`
