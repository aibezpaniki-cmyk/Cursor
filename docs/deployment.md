# Deployment

## Быстрый старт

```bash
git clone <repo>
cd telegram-ai-publisher
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp config/config.example.json config/config.json
# заполните секреты
python src/main.py
```

## Runtime-артефакты

- `logs/app.log`
- `data/publisher.db`
- `analytics/report.json`

Knowledge: [../knowledge/deployment/README.md](../knowledge/deployment/README.md)
