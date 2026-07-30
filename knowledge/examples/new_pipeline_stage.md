# Пример: новый Pipeline Stage

```python
from pipeline.base import PipelineContext, PipelineStage


class TranslateStage(PipelineStage):
    name = "translate"

    def is_enabled(self, context: PipelineContext) -> bool:
        return bool(context.extras.get("enable_translate", False))

    def process(self, context: PipelineContext) -> PipelineContext:
        # mutate context.publication
        return context
```

Добавьте stage в список `PipelineManager.item_stages`.

Шаблон: [../templates/pipeline_stage_template.md](../templates/pipeline_stage_template.md)
