"""Application entry point — AI content pipeline and analytics."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = Path(__file__).resolve().parent
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from analytics import AnalyticsService
from config import Config, ConfigError
from database import Database
from logger import setup_logger
from pipeline.base import PipelineContext
from pipeline.manager import PipelineManager
from providers.provider_manager import ProviderManager
from quality.duplicate_detector import DuplicateDetector
from quality.quality_checker import QualityChecker
from telegram import TelegramPublisher


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="telegram-ai-publisher")
    parser.add_argument(
        "--stats",
        action="store_true",
        help="Show analytics summary and update analytics/report.json",
    )
    return parser.parse_args(argv)


def build_analytics(root: Path, db_path: Path) -> AnalyticsService:
    return AnalyticsService(
        db_path=db_path,
        report_path=root / "analytics" / "report.json",
    )


def run_stats(config: Config, analytics: AnalyticsService) -> int:
    logger = setup_logger(log_level=config.log_level, log_dir=ROOT / "logs")
    if not analytics.initialize():
        logger.error("Analytics initialization failed.")
        return 1
    snapshot = analytics.update_report()
    analytics.statistics.log_summary(snapshot)
    return 0


def run_pipeline(config: Config, analytics: AnalyticsService) -> int:
    logger = setup_logger(log_level=config.log_level, log_dir=ROOT / "logs")
    logger.info("Starting telegram-ai-publisher")
    logger.info("Config loaded: %s", config.as_dict())

    db_path = ROOT / "data" / "publisher.db"
    database = Database(db_path)
    if not database.initialize():
        logger.error("Database initialization failed.")
        return 1
    logger.info("Publications in database: %s", database.count_publications())

    if not analytics.initialize():
        logger.error("Analytics initialization failed.")
        return 1

    duplicate_detector = DuplicateDetector(
        db_path=db_path,
        duplicate_threshold=config.duplicate_threshold,
    )
    if not duplicate_detector.initialize():
        logger.error("DuplicateDetector initialization failed.")
        return 1

    quality_checker = QualityChecker(
        duplicate_detector=duplicate_detector,
        minimum_quality_score=config.minimum_quality_score,
        forbidden_words=config.forbidden_words,
    )

    publisher = TelegramPublisher(
        bot_token=config.bot_token,
        channel_id=config.channel_id,
    )
    provider_manager = ProviderManager(
        ai_providers=config.ai_providers,
        prompts_dir=ROOT / "prompts",
    )

    context = PipelineContext(
        database=database,
        publisher=publisher,
        provider_manager=provider_manager,
        quality_checker=quality_checker,
        duplicate_detector=duplicate_detector,
        publication_history=analytics.history,
        topic_detector=analytics.topic_detector,
        rss_feeds=config.rss_feeds,
        enable_rewrite=config.enable_rewrite,
        enable_title=config.enable_title,
        enable_summary=config.enable_summary,
        enable_publish=config.enable_publish,
        minimum_quality_score=config.minimum_quality_score,
        duplicate_threshold=config.duplicate_threshold,
        forbidden_words=config.forbidden_words,
    )
    stats = PipelineManager(context).run()
    snapshot = analytics.update_report(run_stats=stats)

    logger.info("---------- Итог ----------")
    logger.info("Всего RSS: %s", stats.get("total", 0))
    logger.info("Новых записей: %s", stats.get("new", 0))
    logger.info("Опубликовано: %s", stats.get("published", 0))
    logger.info("Пропущено: %s", stats.get("skipped", 0))
    logger.info("Отклонено: %s", stats.get("rejected", 0))
    logger.info("Ошибок: %s", stats.get("errors", 0))
    logger.info("Analytics recommendations: %s", len(snapshot.recommendations))
    logger.info("--------------------------")

    return 1 if stats.get("errors") else 0


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    config_path = ROOT / "config" / "config.json"
    log_dir = ROOT / "logs"
    db_path = ROOT / "data" / "publisher.db"

    try:
        config = Config(config_path)
    except ConfigError as exc:
        logger = setup_logger(log_level="ERROR", log_dir=log_dir)
        logger.error("Config error:\n%s", exc)
        return 1

    analytics = build_analytics(ROOT, db_path)
    if args.stats:
        return run_stats(config, analytics)
    return run_pipeline(config, analytics)


if __name__ == "__main__":
    raise SystemExit(main())
