"""Application entry point — RSS → Database → Telegram pipeline."""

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
from rss import RSSEntry, RSSReader
from telegram import TelegramPublisher


def format_telegram_message(entry: RSSEntry) -> str:
    """Build the channel message for one RSS entry."""
    return f"📰 {entry.title}\n\n{entry.url}"


def process_entries(
    entries: list[RSSEntry],
    database: Database,
    publisher: TelegramPublisher,
    logger,
) -> dict[str, int]:
    """
    Publish new RSS entries to Telegram and persist results.

    Returns counters: total, new, published, skipped, errors.
    """
    stats = {
        "total": len(entries),
        "new": 0,
        "published": 0,
        "skipped": 0,
        "errors": 0,
    }

    for entry in entries:
        if database.is_published(entry.url):
            logger.info("Пропущено (уже опубликовано): %s", entry.url)
            stats["skipped"] += 1
            continue

        stats["new"] += 1
        message = format_telegram_message(entry)

        if publisher.send_message(message):
            saved = database.add_publication(
                source=entry.source,
                title=entry.title,
                url=entry.url,
                status="success",
                notes=entry.published,
            )
            if saved:
                stats["published"] += 1
                logger.info("Published: %s", entry.url)
            else:
                stats["errors"] += 1
                logger.error(
                    "Sent to Telegram but failed to save publication: %s",
                    entry.url,
                )
        else:
            database.add_publication(
                source=entry.source,
                title=entry.title,
                url=entry.url,
                status="failed",
                notes="telegram send_message failed",
            )
            stats["errors"] += 1
            logger.error("Publish failed: %s", entry.url)

    return stats


def main() -> int:
    config_path = ROOT / "config" / "config.json"
    log_dir = ROOT / "logs"

    try:
        config = Config(config_path)
    except ConfigError as exc:
        logger = setup_logger(log_level="ERROR", log_dir=log_dir)
        logger.error("Config error:\n%s", exc)
        return 1

    logger = setup_logger(
        log_level=config.log_level,
        log_dir=log_dir,
    )
    logger.info("Starting telegram-ai-publisher")
    logger.info("Config loaded: %s", config.as_dict())

    database = Database(ROOT / "data" / "publisher.db")
    if not database.initialize():
        logger.error("Database initialization failed.")
        return 1
    logger.info("Publications in database: %s", database.count_publications())

    reader = RSSReader(config.rss_feeds)
    publisher = TelegramPublisher(
        bot_token=config.bot_token,
        channel_id=config.channel_id,
    )

    entries = reader.fetch()
    stats = process_entries(entries, database, publisher, logger)

    logger.info("---------- Итог ----------")
    logger.info("Всего RSS: %s", stats["total"])
    logger.info("Новых записей: %s", stats["new"])
    logger.info("Опубликовано: %s", stats["published"])
    logger.info("Пропущено: %s", stats["skipped"])
    logger.info("Ошибок: %s", stats["errors"])
    logger.info("--------------------------")

    return 1 if stats["errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
