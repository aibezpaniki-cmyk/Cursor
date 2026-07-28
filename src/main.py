"""Application entry point — Telegram publisher smoke test."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = Path(__file__).resolve().parent
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from config import Config, ConfigError
from database import Database
from logger import setup_logger
from telegram import TelegramPublisher


TEST_MESSAGE = (
    "🍽️\n"
    "Тест публикации.\n"
    "Если вы видите этот текст —\n"
    "Telegram Publisher работает."
)


def main() -> int:
    config_path = ROOT / "config" / "config.json"

    try:
        config = Config(config_path)
    except ConfigError as exc:
        print(f"[config error]\n{exc}", file=sys.stderr)
        return 1

    logger = setup_logger(
        log_level=config.log_level,
        log_dir=ROOT / "logs",
    )
    logger.info("Starting telegram-ai-publisher")
    logger.info("Config loaded: %s", config.as_dict())

    database = Database(ROOT / "data" / "publisher.db")
    if not database.initialize():
        logger.error("Database initialization failed.")
        return 1

    total = database.count_publications()
    logger.info("Publications in database: %s", total)

    publisher = TelegramPublisher(
        bot_token=config.bot_token,
        channel_id=config.channel_id,
    )

    if not publisher.healthcheck():
        logger.error("Healthcheck failed. Test message was not sent.")
        return 1

    if publisher.send_message(TEST_MESSAGE):
        logger.info("Test message sent successfully.")
        return 0

    logger.error("Failed to send test message.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
