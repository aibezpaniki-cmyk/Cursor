"""Application entry point — AI content pipeline, agents, and analytics."""

from __future__ import annotations

import argparse
import contextlib
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from taipu.agents import AgentContext, AgentManager
from taipu.analytics import AnalyticsService
from taipu.clients.telegram_client import TelegramPublisher
from taipu.config import Config, ConfigError
from taipu.content_studio import ContentManager
from taipu.database import Database
from taipu.logger import setup_logger
from taipu.memory import MemoryManager
from taipu.parsers import ParserManager, ResearchManager
from taipu.paths import resolve_project_root
from taipu.pipeline.base import PipelineContext
from taipu.pipeline.manager import PipelineManager
from taipu.providers.provider_manager import ProviderManager
from taipu.publishers import PublisherManager
from taipu.quality.duplicate_detector import DuplicateDetector
from taipu.quality.quality_checker import QualityChecker
from taipu.rss import FeedConditionStore, RSSReader
from taipu.shutdown import install_signal_handlers, shutdown_is_requested, wait_interruptible


class BootstrapError(Exception):
    """Raised when :func:`build_runtime` cannot finish service bootstrap."""

    def __init__(self, message: str, *, exit_code: int = 1) -> None:
        super().__init__(message)
        self.exit_code = exit_code


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="telegram-ai-publisher")
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="Path to config.json (default: <project-root>/config/config.json)",
    )
    parser.add_argument(
        "--stats",
        action="store_true",
        help="Show analytics summary and update analytics/report.json",
    )
    parser.add_argument(
        "--agents",
        action="store_true",
        help="Run the multi-agent chain instead of the classic Pipeline",
    )
    parser.add_argument(
        "--loop",
        action="store_true",
        help="Repeat pipeline/agents cycles until interrupted",
    )
    parser.add_argument(
        "--loop-interval",
        type=float,
        default=None,
        help="Seconds between --loop cycles (default: config loop_interval_seconds)",
    )
    return parser.parse_args(argv)


def build_analytics(root: Path, db_path: Path) -> AnalyticsService:
    return AnalyticsService(
        db_path=db_path,
        report_path=root / "analytics" / "report.json",
        memory_db_path=root / "data" / "memory.db",
        queue_db_path=root / "data" / "queue.db",
    )


@dataclass
class Services:
    """
    Long-lived service handles shared across pipeline/agent runs.

    Built exactly **once per process** from a single ``Config`` snapshot —
    including under ``--loop``, where every cycle reuses the same instance
    instead of rebuilding it. This matters for two reasons:

    1. Resource lifetime: ``TelegramPublisher`` owns a ``requests.Session``
       (connection pool); ``RSSReader`` owns a thread pool and per-worker HTTP
       sessions. Rebuilding these every ``--loop`` cycle without ever calling
       ``close()`` accumulates unclosed sockets over a long run.
    2. Correctness: ``TelegramPublisher._last_send_at`` (the 3s inter-message
       throttle) must survive across cycles. Recreating the client every
       cycle resets that timestamp to 0, defeating the throttle right at the
       start of each cycle and risking Telegram 429s.

    Components that intentionally need **no** ``close()`` (they open a fresh
    SQLite connection per operation and release it in a ``finally`` block):
    ``Database``, ``DuplicateDetector``, ``MemoryManager``, ``PublisherManager``,
    ``FeedConditionStore``, ``QualityChecker``, ``ProviderManager`` (except
    OpenAI-compatible provider HTTP sessions), ``ResearchManager``, ``ContentManager``.

    Config is intentionally **not** re-read between ``--loop`` cycles: it is
    loaded once in ``main()`` before ``build_runtime`` is called, and every
    service below is constructed from that one snapshot. Picking up
    config.json edits requires restarting the process.

    Call :meth:`close` exactly once when the process is shutting down
    (normal or via an exception); it is idempotent if called again.
    """

    logger: Any
    database: Database
    duplicate_detector: DuplicateDetector
    quality_checker: QualityChecker
    publisher: TelegramPublisher
    provider_manager: ProviderManager
    research_manager: ResearchManager
    memory_manager: MemoryManager
    publisher_manager: PublisherManager
    content_manager: ContentManager
    feed_condition_store: FeedConditionStore
    rss_reader: RSSReader
    _closed: bool = field(default=False, init=False, repr=False)

    def rss_reader_factory(self) -> RSSReader:
        """Return the process-wide reader; per-run state resets in :meth:`fetch`."""
        return self.rss_reader

    def rss_extras(self, config: Config, root: Path) -> dict[str, Any]:
        return {
            "feed_cache_path": str(root / "data" / "feed_cache.db"),
            "rss_timeout": config.rss_timeout,
            "rss_max_workers": config.rss_max_workers,
            "rss_reader_factory": self.rss_reader_factory,
        }

    def close(self) -> None:
        """Release owned network resources (Telegram + RSS HTTP sessions)."""
        if self._closed:
            return
        self._closed = True
        try:
            self.publisher.close()
        except Exception:  # noqa: BLE001
            self.logger.exception("Services.close: failed to close Telegram session")
        try:
            self.rss_reader.close()
        except Exception:  # noqa: BLE001
            self.logger.exception("Services.close: failed to close RSS reader")
        try:
            self.provider_manager.close()
        except Exception:  # noqa: BLE001
            self.logger.exception("Services.close: failed to close provider sessions")
        cache = self.provider_manager.rewrite_cache
        if cache is not None:
            try:
                cache.close()
            except Exception:  # noqa: BLE001
                self.logger.exception("Services.close: failed to close rewrite cache")
        self.logger.info("Services: closed")


def build_runtime(
    config: Config,
    analytics: AnalyticsService,
    *,
    root: Path,
) -> Services:
    """
    Shared service bootstrap for pipeline and agents.

    Call once per process; see :class:`Services` for lifetime notes.
    Raises :class:`BootstrapError` on failure (partially constructed
    network resources are released via an internal :class:`contextlib.ExitStack`).
    """
    with contextlib.ExitStack() as stack:
        logger = setup_logger(log_level=config.log_level, log_dir=root / "logs")
        logger.info("Starting telegram-ai-publisher")
        logger.debug("Config loaded: %s", config.as_dict())

        db_path = root / "data" / "publisher.db"
        database = Database(
            db_path,
            in_flight_ttl_minutes=config.in_flight_ttl_minutes,
        )
        if not database.initialize():
            raise BootstrapError("Database initialization failed.")
        logger.info("Publications in database: %s", database.count_publications())

        if not analytics.initialize():
            raise BootstrapError("Analytics initialization failed.")

        duplicate_detector = DuplicateDetector(
            db_path=db_path,
            duplicate_threshold=config.duplicate_threshold,
        )
        if not duplicate_detector.initialize():
            raise BootstrapError("DuplicateDetector initialization failed.")

        quality_checker = QualityChecker(
            duplicate_detector=duplicate_detector,
            minimum_quality_score=config.minimum_quality_score,
            forbidden_words=config.forbidden_words,
        )

        publisher = TelegramPublisher(
            bot_token=config.bot_token,
            channel_id=config.channel_id,
            min_interval_seconds=config.telegram_min_interval_seconds,
        )
        stack.callback(publisher.close)

        publisher_manager = PublisherManager(
            publishers_config=config.publishers,
            bot_token=config.bot_token,
            channel_id=config.channel_id,
            telegram_client=publisher,
            queue_db_path=root / "data" / "queue.db",
            max_attempts=config.publish_max_attempts,
            base_delay_seconds=config.publish_retry_base_delay,
            max_total_attempts=config.publish_max_total_attempts,
        )
        if not publisher_manager.initialize():
            raise BootstrapError("PublisherManager initialization failed.")
        analytics.attach_publishers(publisher_manager)

        provider_manager = ProviderManager(
            ai_providers=config.ai_providers,
            ai_provider=config.ai_provider,
            prompts_dir=root / "prompts",
            max_input_chars=config.max_input_chars,
            max_llm_calls_per_run=config.max_llm_calls_per_run,
            cache_db_path=root / "data" / "rewrite_cache.db",
            rewrite_cache_ttl_hours=config.rewrite_cache_ttl_hours,
        )
        stack.callback(provider_manager.close)
        parser_manager = ParserManager(
            firecrawl=config.firecrawl,
            scrapecreators=config.scrapecreators,
            html=config.html_parser,
            cache_dir=root / "cache",
        )
        research_manager = ResearchManager(parser_manager)
        memory_manager = MemoryManager(db_path=root / "data" / "memory.db")
        if not memory_manager.initialize():
            raise BootstrapError("MemoryManager initialization failed.")
        analytics.attach_memory(memory_manager)

        feed_condition_store = FeedConditionStore(root / "data" / "feed_cache.db")
        rss_reader = RSSReader(
            config.rss_feeds,
            timeout=config.rss_timeout,
            max_workers=config.rss_max_workers,
            max_items_per_run=config.max_items_per_run,
            condition_store=feed_condition_store,
        )
        stack.callback(rss_reader.close)

        studio_cfg = dict(config.content_studio or {})
        studio_enabled = bool(config.enable_content_studio and studio_cfg.get("enabled", True))
        content_manager = ContentManager(
            enabled=studio_enabled,
            platforms=studio_cfg.get("platforms") or None,
            calendar_frequency=str(studio_cfg.get("calendar_frequency") or "standard"),
        )
        analytics.attach_content_studio(content_manager)

        stack.pop_all()
        return Services(
            logger=logger,
            database=database,
            duplicate_detector=duplicate_detector,
            quality_checker=quality_checker,
            publisher=publisher,
            provider_manager=provider_manager,
            research_manager=research_manager,
            memory_manager=memory_manager,
            publisher_manager=publisher_manager,
            content_manager=content_manager,
            feed_condition_store=feed_condition_store,
            rss_reader=rss_reader,
        )


def run_stats(config: Config, analytics: AnalyticsService, *, root: Path) -> int:
    logger = setup_logger(log_level=config.log_level, log_dir=root / "logs")
    if not analytics.initialize():
        logger.error("Analytics initialization failed.")
        return 1
    snapshot = analytics.update_report()
    analytics.statistics.log_summary(snapshot)
    return 0


def run_pipeline(
    services: Services, config: Config, analytics: AnalyticsService, *, root: Path
) -> int:
    context = PipelineContext(
        database=services.database,
        publisher=services.publisher,
        provider_manager=services.provider_manager,
        quality_checker=services.quality_checker,
        duplicate_detector=services.duplicate_detector,
        publication_history=analytics.history,
        topic_detector=analytics.topic_detector,
        publisher_manager=services.publisher_manager,
        content_manager=services.content_manager,
        rss_feeds=config.rss_feeds,
        max_items_per_run=config.max_items_per_run,
        enable_rewrite=config.enable_rewrite,
        enable_title=config.enable_title,
        enable_summary=config.enable_summary,
        enable_publish=config.enable_publish,
        minimum_quality_score=config.minimum_quality_score,
        duplicate_threshold=config.duplicate_threshold,
        forbidden_words=config.forbidden_words,
        extras=services.rss_extras(config, root),
    )
    stats = PipelineManager(context).run()
    snapshot = analytics.update_report(run_stats=stats)
    _log_run_summary(services.logger, stats, snapshot_recommendations=len(snapshot.recommendations))
    return 1 if stats.get("errors") else 0


def run_agents(
    services: Services, config: Config, analytics: AnalyticsService, *, root: Path
) -> int:
    context = AgentContext(
        database=services.database,
        publisher=services.publisher,
        provider_manager=services.provider_manager,
        quality_checker=services.quality_checker,
        duplicate_detector=services.duplicate_detector,
        analytics=analytics,
        publication_history=analytics.history,
        topic_detector=analytics.topic_detector,
        research_manager=services.research_manager,
        memory_manager=services.memory_manager,
        publisher_manager=services.publisher_manager,
        content_manager=services.content_manager,
        rss_feeds=config.rss_feeds,
        max_items_per_run=config.max_items_per_run,
        enable_rewrite=config.enable_rewrite,
        enable_title=config.enable_title,
        enable_summary=config.enable_summary,
        enable_publish=config.enable_publish,
        minimum_quality_score=config.minimum_quality_score,
        duplicate_threshold=config.duplicate_threshold,
        forbidden_words=config.forbidden_words,
        extras=services.rss_extras(config, root),
    )
    report = AgentManager(context).run()
    stats = report.stats
    services.logger.info("AgentReport: %s", report.summary())
    _log_run_summary(services.logger, stats, snapshot_recommendations=None)
    return 1 if stats.get("errors") else 0


def _log_run_summary(
    logger,
    stats: dict[str, int],
    snapshot_recommendations: int | None,
) -> None:
    logger.info("---------- Итог ----------")
    logger.info("Всего RSS: %s", stats.get("total", 0))
    logger.info("Новых записей: %s", stats.get("new", 0))
    logger.info("Опубликовано: %s", stats.get("published", 0))
    logger.info("Пропущено: %s", stats.get("skipped", 0))
    logger.info("Отклонено: %s", stats.get("rejected", 0))
    logger.info("Ошибок: %s", stats.get("errors", 0))
    if snapshot_recommendations is not None:
        logger.info("Analytics recommendations: %s", snapshot_recommendations)
    logger.info("--------------------------")


def run_loop_cycles(
    once: Callable[[], int],
    *,
    interval: float,
    logger: Any,
) -> int:
    """
    Run ``once`` repeatedly until cooperative shutdown is requested.

    ``interval`` is measured from the **start** of each cycle: after ``once()``
    finishes, sleep is ``max(0, interval - elapsed)`` so the wall-clock gap
    between cycle starts is at least ``interval`` when work completes faster.

    Assumes :func:`install_signal_handlers` was already called by the caller
    (``main()`` installs it once, right after ``parse_args``, so single-run
    mode gets cooperative shutdown too — not just ``--loop``).

    Return value reflects **shutdown outcome, not the last cycle's result**:
    this function always returns ``0`` on a clean cooperative shutdown,
    regardless of whether the most recent ``once()`` call returned non-zero.
    The per-cycle ``exit_code`` is only used for logging; callers that need
    the last cycle's status should inspect it via ``once()`` itself (e.g. by
    closing over a mutable result holder).
    """
    exit_code = 0
    cycle = 0
    while True:
        if shutdown_is_requested():
            logger.info("Shutdown requested before loop cycle; exiting cleanly")
            return 0
        cycle += 1
        cycle_started = time.monotonic()
        logger.info("Loop cycle %s starting (interval=%.1fs)", cycle, interval)
        exit_code = once()
        if shutdown_is_requested():
            logger.info("Shutdown requested after loop cycle %s; exiting cleanly", cycle)
            return 0
        elapsed = time.monotonic() - cycle_started
        sleep_for = max(0.0, interval - elapsed)
        logger.info(
            "Loop cycle %s finished exit=%s; sleeping %.1fs "
            "(interval measured from cycle start, elapsed=%.1fs)",
            cycle,
            exit_code,
            sleep_for,
            elapsed,
        )
        if wait_interruptible(sleep_for):
            logger.info("Shutdown requested during loop sleep; exiting cleanly")
            return 0


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    # signal.signal only works from the main thread; if taipu is ever invoked
    # from a worker thread, cooperative shutdown_is_requested() checks still
    # exist but nothing will set them from OS signals.
    with contextlib.suppress(ValueError):
        install_signal_handlers()

    try:
        root = resolve_project_root()
    except FileNotFoundError as exc:
        logger = setup_logger(log_level="ERROR", log_dir=Path.cwd() / "logs")
        logger.error("%s", exc)
        return 1

    config_path = (
        Path(args.config).expanduser().resolve()
        if args.config is not None
        else root / "config" / "config.json"
    )
    log_dir = root / "logs"
    db_path = root / "data" / "publisher.db"

    try:
        config = Config(config_path)
    except ConfigError as exc:
        logger = setup_logger(log_level="ERROR", log_dir=log_dir)
        logger.error("Config error:\n%s", exc)
        return 1

    analytics = build_analytics(root, db_path)
    if args.stats:
        return run_stats(config, analytics, root=root)

    # Built once for the whole process lifetime — see Services docstring.
    try:
        services = build_runtime(config, analytics, root=root)
    except BootstrapError as exc:
        logger = setup_logger(log_level=config.log_level, log_dir=log_dir)
        logger.error("%s", exc)
        return exc.exit_code

    try:

        def _once() -> int:
            if args.agents:
                return run_agents(services, config, analytics, root=root)
            return run_pipeline(services, config, analytics, root=root)

        if not args.loop:
            return _once()

        interval = (
            float(args.loop_interval)
            if args.loop_interval is not None
            else float(config.loop_interval_seconds)
        )
        return run_loop_cycles(_once, interval=interval, logger=services.logger)
    finally:
        services.close()


if __name__ == "__main__":
    raise SystemExit(main())
