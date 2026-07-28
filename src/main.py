"""Application entry point."""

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
from rss import RSSReader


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

    total = database.count_publications()
    logger.info("Publications in database: %s", total)

    reader = RSSReader(config.rss_feeds)
    logger.info("RSS feeds configured: %s", len(config.rss_feeds))
    entries = reader.fetch()
    logger.info("RSS entries found: %s", len(entries))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
