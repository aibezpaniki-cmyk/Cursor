# Deployment

## Локальный запуск

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp config/config.example.json config/config.json
# заполнить BOT_TOKEN, CHANNEL_ID, AI keys
python src/main.py
python src/main.py --stats
```

Документ: [../../docs/deployment.md](../../docs/deployment.md)
