"""Service lifecycle across --loop cycles, logger idempotency, signal handling."""

from __future__ import annotations

import json
import logging
import signal
import tempfile
import time
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from taipu import logger as logger_module
from taipu import main as main_module
from taipu.logger import setup_logger
from taipu.shutdown import (
    install_signal_handlers,
    reset_shutdown_state,
    shutdown_requested,
)


class _MutableClock:
    """Monotonic clock for signal-handler tests; extra calls return fallback."""

    def __init__(self, values: list[float] | None = None, *, fallback: float = 9999.0) -> None:
        self._values = list(values or [])
        self.fallback = fallback

    def __call__(self) -> float:
        if self._values:
            return self._values.pop(0)
        return self.fallback


@contextmanager
def _preserved_signal_handlers():
    """Save/restore SIGINT and SIGTERM handlers around a test (thread-safe-ish)."""
    old_int = signal.getsignal(signal.SIGINT)
    old_term = signal.getsignal(signal.SIGTERM)
    try:
        yield
    finally:
        signal.signal(signal.SIGINT, old_int)
        signal.signal(signal.SIGTERM, old_term)


def _write_config(root: Path) -> Path:
    config_dir = root / "config"
    config_dir.mkdir(parents=True, exist_ok=True)
    config_path = config_dir / "config.json"
    config_path.write_text(
        json.dumps(
            {
                "BOT_TOKEN": "123456:realtoken-not-a-placeholder",
                "CHANNEL_ID": "@test_channel",
                "RSS_FEEDS": [],
                "ai_provider": "mock",
                "enable_publish": False,
                "loop_interval_seconds": 0,
            }
        ),
        encoding="utf-8",
    )
    return config_path


class ServiceLifecycleTests(unittest.TestCase):
    """Task 1: build_runtime once per process; close() once at exit."""

    def setUp(self) -> None:
        reset_shutdown_state()

    def tearDown(self) -> None:
        reset_shutdown_state()

    def test_services_built_once_and_closed_once_across_loop_cycles(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_config(root)

            cycles_seen: list[int] = []
            publishers_seen: list[int] = []

            def fake_run_pipeline(services, config, analytics, *, root):  # noqa: ANN001
                cycles_seen.append(1)
                publishers_seen.append(id(services.publisher))
                if len(cycles_seen) >= 3:
                    shutdown_requested.set()
                return 0

            build_runtime_spy = patch.object(
                main_module, "build_runtime", wraps=main_module.build_runtime
            )
            close_calls: list[int] = []
            original_close = main_module.Services.close

            def counting_close(self):  # noqa: ANN001
                close_calls.append(1)
                return original_close(self)

            with (
                patch.object(main_module, "run_pipeline", side_effect=fake_run_pipeline),
                build_runtime_spy as build_spy,
                patch.object(main_module.Services, "close", counting_close),
                patch.dict("os.environ", {"TAIPU_HOME": str(root)}),
            ):
                exit_code = main_module.main(["--loop", "--loop-interval", "0"])

            self.assertEqual(exit_code, 0)
            self.assertEqual(build_spy.call_count, 1)
            self.assertEqual(len(cycles_seen), 3)
            # Same TelegramPublisher instance (and therefore same requests.Session
            # and _last_send_at) reused across all 3 cycles.
            self.assertEqual(len(set(publishers_seen)), 1)
            self.assertEqual(len(close_calls), 1)

    def test_throttle_timestamp_survives_across_cycles(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_config(root)

            seen_timestamps: list[float] = []

            def fake_run_pipeline(services, config, analytics, *, root):  # noqa: ANN001
                prior = services.publisher._last_send_at
                if len(seen_timestamps) == 1:
                    self.assertEqual(prior, seen_timestamps[0])
                services.publisher._last_send_at = time.monotonic()
                seen_timestamps.append(services.publisher._last_send_at)
                if len(seen_timestamps) >= 2:
                    shutdown_requested.set()
                return 0

            with (
                patch.object(main_module, "run_pipeline", side_effect=fake_run_pipeline),
                patch.dict("os.environ", {"TAIPU_HOME": str(root)}),
            ):
                main_module.main(["--loop", "--loop-interval", "0"])

            self.assertEqual(len(seen_timestamps), 2)

    def test_services_close_is_idempotent(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_config(root)
            with patch.dict("os.environ", {"TAIPU_HOME": str(root)}):
                from taipu.config import Config
                from taipu.main import build_analytics, build_runtime

                config = Config(root / "config" / "config.json")
                analytics = build_analytics(root, root / "data" / "publisher.db")
                services = build_runtime(config, analytics, root=root)

            with (
                patch.object(
                    services.publisher, "close", wraps=services.publisher.close
                ) as close_spy,
                patch.object(
                    services.rss_reader, "close", wraps=services.rss_reader.close
                ) as rss_close_spy,
            ):
                services.close()
                services.close()
                services.close()
            close_spy.assert_called_once()
            rss_close_spy.assert_called_once()


class LoggerIdempotencyTests(unittest.TestCase):
    """Task 2: setup_logger must not attach duplicate handlers."""

    def setUp(self) -> None:
        self._configured = logger_module._CONFIGURED
        self._agents_configured = logger_module._AGENTS_CONFIGURED
        self._memory_configured = logger_module._MEMORY_CONFIGURED
        self._saved_handlers = {
            name: list(logging.getLogger(name).handlers)
            for name in (
                logger_module._LOGGER_NAME,
                logger_module._AGENTS_LOGGER_NAME,
                logger_module._MEMORY_LOGGER_NAME,
            )
        }
        logger_module._CONFIGURED = False
        logger_module._AGENTS_CONFIGURED = False
        logger_module._MEMORY_CONFIGURED = False
        logging.getLogger(logger_module._LOGGER_NAME).handlers.clear()
        logging.getLogger(logger_module._AGENTS_LOGGER_NAME).handlers.clear()
        logging.getLogger(logger_module._MEMORY_LOGGER_NAME).handlers.clear()

    def tearDown(self) -> None:
        logger_module._CONFIGURED = self._configured
        logger_module._AGENTS_CONFIGURED = self._agents_configured
        logger_module._MEMORY_CONFIGURED = self._memory_configured
        for name, handlers in self._saved_handlers.items():
            logger = logging.getLogger(name)
            logger.handlers.clear()
            logger.handlers.extend(handlers)

    def test_double_setup_attaches_handlers_once(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log_dir = Path(tmp)
            logger1 = setup_logger(log_level="INFO", log_dir=log_dir)
            handler_count_1 = len(logger1.handlers)
            logger2 = setup_logger(log_level="INFO", log_dir=log_dir)
            handler_count_2 = len(logger2.handlers)

            self.assertIs(logger1, logger2)
            self.assertEqual(handler_count_1, handler_count_2)
            self.assertEqual(handler_count_1, 2)  # console + file

    def test_double_setup_writes_line_once(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log_dir = Path(tmp)
            setup_logger(log_level="INFO", log_dir=log_dir)
            setup_logger(log_level="INFO", log_dir=log_dir)
            logger = logging.getLogger(logger_module._LOGGER_NAME)
            logger.info("unique-marker-line-for-idempotency-test")
            for handler in logger.handlers:
                handler.flush()
            log_file = log_dir / "app.log"
            content = log_file.read_text(encoding="utf-8")
            self.assertEqual(content.count("unique-marker-line-for-idempotency-test"), 1)


class SignalHandlerInstallationTests(unittest.TestCase):
    """Task 3: install_signal_handlers is called from main() for every mode."""

    def setUp(self) -> None:
        reset_shutdown_state()

    def tearDown(self) -> None:
        reset_shutdown_state()

    def test_main_installs_signal_handlers_even_without_loop(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_config(root)
            with (
                patch.object(main_module, "install_signal_handlers") as install_mock,
                patch.object(main_module, "run_pipeline", return_value=0),
                patch.dict("os.environ", {"TAIPU_HOME": str(root)}),
            ):
                main_module.main([])
            install_mock.assert_called_once()

    def test_install_signal_handlers_value_error_is_swallowed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_config(root)
            with (
                patch.object(
                    main_module,
                    "install_signal_handlers",
                    side_effect=ValueError("not main thread"),
                ),
                patch.object(main_module, "run_pipeline", return_value=0),
                patch.dict("os.environ", {"TAIPU_HOME": str(root)}),
            ):
                exit_code = main_module.main([])
            self.assertEqual(exit_code, 0)


class SecondSignalGraceWindowTests(unittest.TestCase):
    """Task 4: second signal within 10s forces exit; after the window, resets."""

    def setUp(self) -> None:
        reset_shutdown_state()

    def tearDown(self) -> None:
        reset_shutdown_state()

    def test_second_signal_within_window_exits_130(self) -> None:
        with _preserved_signal_handlers():
            install_signal_handlers()
            with patch("taipu.shutdown.time.monotonic", _MutableClock([0.0, 5.0])):
                signal.raise_signal(signal.SIGINT)  # t=0: sets shutdown + 10s deadline
                self.assertTrue(shutdown_requested.is_set())
                with self.assertRaises(SystemExit) as ctx:
                    signal.raise_signal(signal.SIGINT)  # t=5: within window -> hard exit
            self.assertEqual(ctx.exception.code, 130)

    def test_signal_after_window_elapsed_does_not_force_exit(self) -> None:
        with _preserved_signal_handlers():
            install_signal_handlers()
            with patch("taipu.shutdown.time.monotonic", _MutableClock([0.0, 1000.0])):
                signal.raise_signal(signal.SIGINT)  # t=0: sets shutdown + 10s deadline
                try:
                    signal.raise_signal(signal.SIGINT)  # t=1000: window long elapsed
                except SystemExit:
                    self.fail("stale second signal (window elapsed) should not force exit")
            # Shutdown was already requested (from the first signal) and remains so;
            # the second, stale signal is treated as a fresh first signal — it just
            # restarts the 10s force-exit window instead of killing the process.
            self.assertTrue(shutdown_requested.is_set())

    def test_second_signal_exits_130_end_to_end(self) -> None:
        with _preserved_signal_handlers():
            install_signal_handlers()
            signal.raise_signal(signal.SIGINT)  # first signal: sets shutdown_requested
            self.assertTrue(shutdown_requested.is_set())
            with self.assertRaises(SystemExit) as ctx:
                signal.raise_signal(signal.SIGINT)  # second, within window: hard exit
            self.assertEqual(ctx.exception.code, 130)


if __name__ == "__main__":
    unittest.main()
