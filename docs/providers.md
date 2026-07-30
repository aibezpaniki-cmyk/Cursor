# Providers

Система AI-провайдеров.

## ProviderManager

```mermaid
sequenceDiagram
  participant P as Processor/Stage
  participant M as ProviderManager
  participant PM as PromptManager
  participant OR as OpenRouter
  participant HY as Hydra
  participant HF as HuggingFace
  P->>M: rewrite(publication, prompt)
  M->>PM: render(prompt, vars)
  PM-->>M: rendered prompt
  M->>OR: rewrite
  alt ok
    OR-->>M: publication
  else fail
    M->>HY: rewrite
    alt ok
      HY-->>M: publication
    else fail
      M->>HF: rewrite
      alt ok
        HF-->>M: publication
      else fail
        M-->>P: original publication
      end
    end
  end
```

## Контракт

`BaseProvider.rewrite(publication: Publication, prompt: str) -> Publication`

Обычно меняется только `publication.text`.

Knowledge: [../knowledge/providers/README.md](../knowledge/providers/README.md)
