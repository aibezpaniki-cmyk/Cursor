"""Project-wide logging setup."""

from __future__ import annotations

import logging
import sys
from pathlib import Path


_LOGGER_NAME = "telegram_ai_publisher"
_CONFIGURED = False


def setup_logger(
    log_level: str = "INFO",
    log_dir: str | Path | None = None,
) -> logging.Logger:
    """
    Configure the shared application logger.

    Logs go to both the console and ``logs/app.log``.
    Safe to call multiple times — handlers are attached only once.
    """
    global _CONFIGURED

    logger = logging.getLogger(_LOGGER_NAME)
    level = getattr(logging, str(log_level).upper(), logging.INFO)
    logger.setLevel(level)

    if _CONFIGURED:
        logger.setLevel(level)
        for handler in logger.handlers:
            handler.setLevel(level)
        return logger

    if log_dir is None:
        log_dir = Path(__file__).resolve().parent.parent / "logs"
    else:
        log_dir = Path(log_dir)

    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "app.log"

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(level)
    console_handler.setFormatter(formatter)

    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setLevel(level)
    file_handler.setFormatter(formatter)

    logger.addHandler(console_handler)
    logger.addHandler(file_handler)
    logger.propagate = False

    _CONFIGURED = True
    return logger


def get_logger() -> logging.Logger:
    """Return the shared logger (creates a default one if needed)."""
    logger = logging.getLogger(_LOGGER_NAME)
    if not logger.handlers:
        return setup_logger()
    return logger
