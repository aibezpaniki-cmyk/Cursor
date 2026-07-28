# Knowledge Graph

Граф связей между сущностями в `data/memory.db` (таблица `relations`).

## Примеры связей

- Компания → Продукт (`OpenAI —produces→ ChatGPT`)
- Компания → Руководитель (`Person —leads→ Company`)
- Страна → Компания (`Company —located_in→ Country`)
- Человек → Компания
- Технология → Компания

```mermaid
flowchart LR
  OpenAI[OpenAI] -->|produces| ChatGPT[ChatGPT]
  OpenAI -->|produces| GPT4[GPT-4]
  OpenAI -->|produces| GPT5[GPT-5]
  Microsoft[Microsoft] -->|partners_with| OpenAI
  Microsoft -->|produces| Copilot[Copilot]
  Google[Google] -->|produces| Gemini[Gemini]
  Anthropic[Anthropic] -->|produces| Claude[Claude]
```

См. также: [Memory System](../memory/README.md)
