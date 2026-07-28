# Pipeline

- Новый шаг = новый `PipelineStage`
- Логируйте start/end через базовый `run()`
- Per-item ошибки — `continue`, не abort всего прогона
- Флаги включения (`enable_*`) читайте из context/config
- Validation/Publish не обходите для “быстрых” экспериментов в main
