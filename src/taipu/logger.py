"""Project-wide logging setup."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

from taipu.paths import resolve_project_root

_LOGGER_NAME = "telegram_ai_publisher"
_AGENTS_LOGGER_NAME = "telegram_ai_publisher.agents"
_MEMORY_LOGGER_NAME = "telegram_ai_publisher.memory"
_CONFIGURED = False
_AGENTS_CONFIGURED = False
_MEMORY_CONFIGURED = False
_LOG_DIR: Path | None = None


def _resolve_log_dir(log_dir: str | Path | None) -> Path:
    if log_dir is None:
        if _LOG_DIR is not None:
            return _LOG_DIR
        return resolve_project_root() / "logs"
    return Path(log_dir)


def setup_logger(
    log_level: str = "INFO",
    log_dir: str | Path | None = None,
) -> logging.Logger:
    """
    Configure the shared application logger.

    Logs go to both the console and ``logs/app.log``.
    Also prepares ``logs/agents.log`` and ``logs/memory.log``.
    Safe to call multiple times — handlers are attached only once.
    """
    global _CONFIGURED, _LOG_DIR

    logger = logging.getLogger(_LOGGER_NAME)
    level = getattr(logging, str(log_level).upper(), logging.INFO)
    logger.setLevel(level)

    resolved_dir = _resolve_log_dir(log_dir)
    _LOG_DIR = resolved_dir
    resolved_dir.mkdir(parents=True, exist_ok=True)

    if _CONFIGURED:
        logger.setLevel(level)
        for handler in logger.handlers:
            handler.setLevel(level)
        setup_agents_logger(log_level=log_level, log_dir=resolved_dir)
        setup_memory_logger(log_level=log_level, log_dir=resolved_dir)
        return logger

    log_file = resolved_dir / "app.log"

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
    setup_agents_logger(log_level=log_level, log_dir=resolved_dir)
    setup_memory_logger(log_level=log_level, log_dir=resolved_dir)
    return logger


def setup_agents_logger(
    log_level: str = "INFO",
    log_dir: str | Path | None = None,
) -> logging.Logger:
    """Configure the dedicated multi-agent logger writing to ``logs/agents.log``."""
    global _AGENTS_CONFIGURED, _LOG_DIR

    logger = logging.getLogger(_AGENTS_LOGGER_NAME)
    level = getattr(logging, str(log_level).upper(), logging.INFO)
    logger.setLevel(level)

    resolved_dir = _resolve_log_dir(log_dir)
    _LOG_DIR = resolved_dir
    resolved_dir.mkdir(parents=True, exist_ok=True)
    log_file = resolved_dir / "agents.log"

    if _AGENTS_CONFIGURED:
        logger.setLevel(level)
        for handler in logger.handlers:
            handler.setLevel(level)
        return logger

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setLevel(level)
    file_handler.setFormatter(formatter)

    logger.addHandler(file_handler)
    logger.propagate = False
    _AGENTS_CONFIGURED = True
    return logger


def setup_memory_logger(
    log_level: str = "INFO",
    log_dir: str | Path | None = None,
) -> logging.Logger:
    """Configure the dedicated memory logger writing to ``logs/memory.log``."""
    global _MEMORY_CONFIGURED, _LOG_DIR

    logger = logging.getLogger(_MEMORY_LOGGER_NAME)
    level = getattr(logging, str(log_level).upper(), logging.INFO)
    logger.setLevel(level)

    resolved_dir = _resolve_log_dir(log_dir)
    _LOG_DIR = resolved_dir
    resolved_dir.mkdir(parents=True, exist_ok=True)
    log_file = resolved_dir / "memory.log"

    if _MEMORY_CONFIGURED:
        logger.setLevel(level)
        for handler in logger.handlers:
            handler.setLevel(level)
        return logger

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setLevel(level)
    file_handler.setFormatter(formatter)

    logger.addHandler(file_handler)
    logger.propagate = False
    _MEMORY_CONFIGURED = True
    return logger


def get_logger() -> logging.Logger:
    """Return the shared logger (creates a default one if needed)."""
    logger = logging.getLogger(_LOGGER_NAME)
    if not logger.handlers:
        return setup_logger()
    return logger


def get_agents_logger() -> logging.Logger:
    """Return the agents logger (creates a default one if needed)."""
    logger = logging.getLogger(_AGENTS_LOGGER_NAME)
    if not logger.handlers:
        return setup_agents_logger()
    return logger


def get_memory_logger() -> logging.Logger:
    """Return the memory logger (creates a default one if needed)."""
    logger = logging.getLogger(_MEMORY_LOGGER_NAME)
    if not logger.handlers:
        return setup_memory_logger()
    return logger
