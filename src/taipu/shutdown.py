"""Cooperative shutdown for long-running ``--loop`` mode (and single runs)."""

from __future__ import annotations

import signal
import threading
import time

shutdown_requested = threading.Event()
_second_signal_deadline: float | None = None

#: Grace window: a second SIGINT/SIGTERM within this many seconds of the
#: first forces an immediate exit. After the window elapses, the next signal
#: is treated as a fresh "first" signal (does not force exit) — this avoids
#: killing the process on an accidental double Ctrl+C minutes apart.
_FORCE_EXIT_WINDOW_SECONDS = 10.0


def install_signal_handlers() -> None:
    """
    Register SIGINT/SIGTERM handlers that set ``shutdown_requested``.

    Behavior:
    - First signal: sets ``shutdown_requested`` so cooperative checks
      (loop sleep, pipeline/agent item boundaries, queue job boundaries)
      can finish current work and exit cleanly with code 0.
    - A second signal arriving within ``_FORCE_EXIT_WINDOW_SECONDS`` of the
      first: raises ``SystemExit(130)`` for an immediate hard exit.
    - A signal arriving after the window has elapsed (shutdown already
      requested, but stale): treated as a fresh first signal — it does not
      force an exit, it just restarts the 10s force-exit window.

    Must be called from the main thread; ``signal.signal`` raises
    ``ValueError`` otherwise (callers should catch this if they may run in a
    worker thread).
    """

    def _handler(_signum: int, _frame: object | None) -> None:
        global _second_signal_deadline
        now = time.monotonic()
        if shutdown_requested.is_set():
            if _second_signal_deadline is not None and now < _second_signal_deadline:
                raise SystemExit(130)
            _second_signal_deadline = now + _FORCE_EXIT_WINDOW_SECONDS
            return
        shutdown_requested.set()
        _second_signal_deadline = now + _FORCE_EXIT_WINDOW_SECONDS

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
