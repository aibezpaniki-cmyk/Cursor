# Пример: новый Prompt

1. Создайте `prompts/newsflash.txt`:

```text
Сделай короткий newsflash для Telegram.

Требования:
- максимум 60 слов;
- сохранить факты.

Текст:
{{text}}
```

2. Вызов:

```python
processor.rewrite(publication, prompt="newsflash")
# или в stage:
context.provider_manager.rewrite(publication, prompt="newsflash")
```

Шаблон: [../templates/prompt_template.md](../templates/prompt_template.md)
