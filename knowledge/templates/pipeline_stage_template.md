# Pipeline Stage template

```python
from pipeline.base import PipelineContext, PipelineStage


class MyStage(PipelineStage):
    name = "my_stage"

    def is_enabled(self, context: PipelineContext) -> bool:
        return True

    def process(self, context: PipelineContext) -> PipelineContext:
        # use context.publication / context.extras
        return context
```
