"""Cooperative shutdown for long-running ``--loop`` mode."""

from __future__ import annotations

import signal
import threading
import time

shutdown_requested = threading.Event()
_second_signal_deadline: float | None = None


def install_signal_handlers() -> None:
    """Register SIGINT/SIGTERM handlers that set ``shutdown_requested``."""

    def _handler(signum: int, _frame: object | None) -> None:
        global _second_signal_deadline
        if shutdown_requested.is_set():
            if _second_signal_deadline is not None and time.monotonic() < _second_signal_deadline:
                raise SystemExit(130)
            raise SystemExit(130)
        shutdown_requested.set()
        _second_signal_deadline = time.monotonic() + 10.0

    signal.signal(signal.SIGINT, _handler)
    signal.signal(signal.SIGTERM, _handler)


def shutdown_is_requested() -> bool:
    """Return True when a shutdown signal has been received."""
    return shutdown_requested.is_set()


def wait_interruptible(seconds: float) -> bool:
    """
    Block up to ``seconds``.

    Returns True when ``shutdown_requested`` is set (caller should exit cleanly).
    """
    return shutdown_requested.wait(timeout=max(0.0, float(seconds)))


def reset_shutdown_state() -> None:
    """Clear shutdown state (tests only)."""
    global _second_signal_deadline
    shutdown_requested.clear()
    _second_signal_deadline = None
