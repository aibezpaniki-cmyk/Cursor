# Providers

AI-провайдеры подключаются через общий контракт `BaseProvider`.

## Компоненты

- `BaseProvider.rewrite(publication, prompt)`
- `ProviderManager` — OpenRouter → Hydra → HuggingFace → original text
- `ProviderFactory` — ручной выбор одного провайдера
- `MockProvider` — no-op

## Fallback

```mermaid
flowchart TD
  A[ProviderManager.rewrite] --> B[OpenRouter]
  B -->|fail| C[Hydra]
  C -->|fail| D[HuggingFace]
  D -->|fail| E[Original Publication]
  B -->|ok| F[Rewritten text]
  C -->|ok| F
  D -->|ok| F
```

## Конфиг

См. `config/config.example.json` → `AI_PROVIDERS`.

Документ: [../../docs/providers.md](../../docs/providers.md)  
Пример провайдера: [../examples/new_ai_provider.md](../examples/new_ai_provider.md)
