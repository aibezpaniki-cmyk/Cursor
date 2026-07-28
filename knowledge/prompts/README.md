# Prompts

Промпты хранятся в `prompts/*.txt` и загружаются через `PromptManager`.

## Возможности

- UTF-8
- кэш + авто-reload по mtime
- переменные: `{{text}}`, `{{title}}`, `{{source}}`, `{{url}}`, `{{date}}`
- `PromptNotFoundError`

## Файлы

`telegram`, `dzen`, `vk`, `wordpress`, `summary`, `title`, `seo`

Документ: [../../docs/prompt_manager.md](../../docs/prompt_manager.md)  
Пример: [../examples/new_prompt.md](../examples/new_prompt.md)
