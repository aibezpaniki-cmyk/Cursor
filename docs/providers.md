# AI providers and routing

Taipu selects AI backends from `AI_PROVIDERS` in `config/config.json`. Model names
and API endpoints are **never** hardcoded in Python — they live only in config and
in this document.

## Built-in providers

| Name | Type | Notes |
|------|------|-------|
| `mock` | offline | Deterministic rewrite for tests and dry runs |
| `openrouter` | legacy | OpenRouter OpenAI-compatible API |
| `hydra` | legacy | Hydra AI OpenAI-compatible API |
| `huggingface` | legacy | Hugging Face Inference or OpenAI-compatible URL |

Legacy entries sit at the top level of `AI_PROVIDERS` (same shape as before Phase 4a).

## OpenAI-compatible providers

Add arbitrary endpoints under `AI_PROVIDERS.providers`:

```json
"providers": {
  "my_endpoint": {
    "type": "openai_compatible",
    "enabled": true,
    "base_url": "https://api.example.com/v1",
    "api_key_env": "MY_ENDPOINT_API_KEY",
    "model": "my-model-id",
    "timeout": 60,
    "max_tokens": 2048,
    "temperature": 0.3
  }
}
```

| Field | Required | Default | Description |
|-------|----------|---------|-------------|
| `type` | yes | — | Must be `"openai_compatible"` |
| `enabled` | no | `true` | Skip provider when `false` |
| `base_url` | yes | — | API root (e.g. `https://host/v1`) |
| `api_key` | no* | `""` | Inline API key (discouraged for production) |
| `api_key_env` | no* | `""` | Environment variable holding the API key |
| `model` | yes | — | Model id sent in the request body |
| `timeout` | no | `60` | HTTP timeout in seconds |
| `max_tokens` | no | `4096` | `max_tokens` in the chat request (some endpoints expect `max_completion_tokens` instead — configure the field name via your provider's API docs; Taipu sends `max_tokens`) |
| `temperature` | no | `0.3` | Sampling temperature |

Some OpenAI-compatible hosts (e.g. newer OpenAI model families) document
`max_completion_tokens` instead of `max_tokens`. Taipu always sends
`max_tokens` in the request body; if your endpoint rejects that field, use a
proxy/gateway that accepts it or wait for a future config knob.

## Prompt → routing task mapping

`ProviderManager.PROMPT_TO_TASK` maps prompt template names to routing keys:

| Prompt name | Routing task |
|-------------|--------------|
| `telegram` | `rewrite` |
| `summary` | `summary` |
| `title` | `title` |
| `seo` | `seo` |
| *(anything else)* | `default` |

Unknown prompt names resolve to the `default` routing chain.

\* At least one of `api_key` or `api_key_env` must be set.

### Environment variables

| Provider (example) | Variable |
|--------------------|----------|
| OpenRouter | inline `api_key` in config (`YOUR_OPENROUTER_API_KEY`) |
| Hydra | inline `api_key` (`YOUR_HYDRA_API_KEY`) |
| Hugging Face | inline `api_key` (`YOUR_HUGGINGFACE_TOKEN`) |
| `local_llm` (example) | `LOCAL_LLM_API_KEY` via `api_key_env` |

## Routing

Per-task provider chains live under `AI_PROVIDERS.routing`:

```json
"routing": {
  "rewrite": ["openrouter", "hydra"],
  "summary": ["openrouter"],
  "title": ["openrouter"],
  "seo": ["openrouter"],
  "default": ["openrouter", "hydra", "huggingface"]
}
```

| Task key | Pipeline prompt | Used by |
|----------|-----------------|---------|
| `rewrite` | `telegram` | Rewrite stage / RewriteAgent |
| `summary` | `summary` | Summary stage / SummaryAgent |
| `title` | `title` | Title stage / TitleAgent |
| `seo` | `seo` | SEOAgent |
| `default` | (fallback) | Unknown prompt names |

Resolution order for each call:

1. `routing[task]` when `ai_provider` is `"auto"`
2. `routing["default"]`
3. Legacy chain: `openrouter` → `hydra` → `huggingface`

When `ai_provider` is a specific name (`mock`, `openrouter`, …), only that
provider is used for every task.

Unknown names in a routing list are logged at **ERROR** during startup and
skipped — startup never crashes.

## `ai_provider` modes

| Value | Behaviour |
|-------|-----------|
| `auto` | Use routing (or legacy chain) |
| `mock` | Offline mock only |
| `openrouter` / `hydra` / `huggingface` | Single named provider |

## Error handling

| Error | Effect |
|-------|--------|
| `ProviderAuthError` | Skip that provider for the rest of the pipeline run |
| `ProviderPermanentError` | Skip that provider for the rest of the pipeline run (400/404/422) |
| `ProviderRateLimitError` | When `Retry-After` ≤ 5s, sleep (interruptible) and retry the same provider once; otherwise try next provider with no sleep |
| `ProviderTransientError` | Try next provider |
| Other exceptions | Logged with traceback, try next provider |

If every provider fails, the publication is returned unchanged (same as before).

## Example: offline / no paid keys

`config/config.example.json` ships with `ai_provider: "mock"` and all routing
tasks pointing at `mock`. Paid providers are present but `"enabled": false`.

## Backward compatibility

Configs without `providers` or `routing` keys behave exactly as before Phase 4a:
`ai_provider: "auto"` walks `openrouter` → `hydra` → `huggingface` using the
top-level provider entries.
