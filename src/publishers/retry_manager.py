"""RetryManager — exponential backoff for publication queue jobs."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from logger import get_logger
from publishers.queue import PublicationQueue, QueueItem


class RetryManager:
    """
    Decide retry vs fail and compute next retry timestamps.

    Backoff: ``base_delay * 2 ** (attempts - 1)`` seconds.
    """

    def __init__(
        self,
        queue: PublicationQueue,
        max_attempts: int = 3,
        base_delay_seconds: float = 30.0,
    ) -> None:
        self.queue = queue
        self.max_attempts = max(1, int(max_attempts))
        self.base_delay_seconds = max(1.0, float(base_delay_seconds))
        self.logger = get_logger()

    def next_retry_at(self, attempts: int) -> str:
        delay = self.base_delay_seconds * (2 ** max(0, attempts - 1))
        when = datetime.now(timezone.utc) + timedelta(seconds=delay)
        return when.isoformat()

    def handle_failure(
        self,
        item: QueueItem,
        *,
        error: str,
        duration: float = 0.0,
    ) -> str:
        """
        Update queue item after a failed publish.

        Returns the resulting status: ``retry`` or ``failed``.
        """
        attempts = int(item.attempts) + 1
        max_attempts = int(item.max_attempts or self.max_attempts)
        if attempts < max_attempts:
            retry_at = self.next_retry_at(attempts)
            self.queue.mark_retry(
                item.id,
                attempts=attempts,
                next_retry_at=retry_at,
                error=error,
                duration=duration,
            )
            self.logger.warning(
                "RetryManager: retry platform=%s id=%s attempt=%s/%s next=%s error=%s",
                item.platform,
                item.id,
                attempts,
                max_attempts,
                retry_at,
                error,
            )
            return "retry"

        self.queue.mark_failed(
            item.id,
            attempts=attempts,
            error=error,
            duration=duration,
        )
        self.logger.error(
            "RetryManager: failed permanently platform=%s id=%s attempts=%s error=%s",
            item.platform,
            item.id,
            attempts,
            error,
        )
        return "failed"
