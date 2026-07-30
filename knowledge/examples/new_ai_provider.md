# Пример: новый AI Provider

1. Создайте `src/providers/my_provider.py`:

```python
from dataclasses import replace
from providers.base_provider import BaseProvider
from providers.settings import ProviderConfig, openai_chat_rewrite


class MyProvider(BaseProvider):
    def __init__(self, config: ProviderConfig) -> None:
        self.config = config

    def rewrite(self, publication, prompt: str):
        text = openai_chat_rewrite(
            provider_name="my",
            config=self.config,
            prompt=prompt,
        )
        return replace(publication, text=text)
```

2. Зарегистрируйте в `ProviderFactory` и/или `ProviderManager.CHAIN`.
3. Добавьте блок в `config.json` → `AI_PROVIDERS.my`.
4. Опишите решение в `knowledge/decisions/` при необходимости.

Шаблон: [../templates/provider_template.md](../templates/provider_template.md)
