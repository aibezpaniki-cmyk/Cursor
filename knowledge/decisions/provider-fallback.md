# Decision: ProviderManager fallback

## Status

Accepted

## Context

Один AI-провайдер может быть недоступен или дорогим.

## Decision

`ProviderManager` пробует OpenRouter → Hydra → HuggingFace. При полном отказе возвращает исходный `Publication`.

## Consequences

+ Устойчивость пайплайна  
+ Processor не знает конкретный backend  
- Нужна аккуратная конфигурация ключей
