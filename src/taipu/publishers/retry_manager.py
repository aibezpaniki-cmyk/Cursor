"""RetryManager — exponential backoff for publication queue jobs."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from taipu.errors import PublishError, RateLimitError
from taipu.logger import get_logger
from taipu.publishers.queue import PublicationQueue, QueueItem


class RetryManager:
    """
    Decide retry vs fail and compute next retry timestamps.

    Retries only when the failure is marked retryable (typed ``PublishError``
    or an explicit ``retryable=True`` flag). Backoff:
    ``base_delay * 2 ** (attempts - 1)`` seconds, or ``retry_after`` when set.

    This is the **only** send-retry layer for Telegram POSTs. HTTPAdapter
    retries are GET-only; ``publish_max_attempts`` (default 3) caps queue
    retries for a claimed publication.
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

    def next_retry_at(
        self,
        attempts: int,
        *,
        retry_after: float | None = None,
    ) -> str:
        if retry_after is not None and retry_after > 0:
            delay = float(retry_after)
        else:
            delay = self.base_delay_seconds * (2 ** max(0, attempts - 1))
        when = datetime.now(UTC) + timedelta(seconds=delay)
        return when.isoformat()

    def handle_failure(
        self,
        item: QueueItem,
        *,
        error: str,
        duration: float = 0.0,
        retryable: bool = True,
        retry_after: float | None = None,
        exc: BaseException | None = None,
    ) -> str:
        """
        Update queue item after a failed publish.

        Returns the resulting status: ``retry`` or ``failed``.
        Non-retryable errors (including ``AuthError``) fail immediately.
        """
        if exc is not None and isinstance(exc, PublishError):
            retryable = bool(exc.retryable)
            if isinstance(exc, RateLimitError) and exc.retry_after is not None:
                retry_after = float(exc.retry_after)

        attempts = int(item.attempts) + 1
        max_attempts = int(item.max_attempts or self.max_attempts)

        if not retryable:
            self.queue.mark_failed(
                item.id,
                attempts=attempts,
                error=error,
                duration=duration,
            )
            self.logger.error(
                "RetryManager: non-retryable failure platform=%s id=%s error=%s",
                item.platform,
                item.id,
                error,
            )
            return "failed"

        if attempts < max_attempts:
            next_at = self.next_retry_at(attempts, retry_after=retry_after)
            self.queue.mark_retry(
                item.id,
                attempts=attempts,
                next_retry_at=next_at,
                error=error,
                duration=duration,
            )
            self.logger.warning(
                "RetryManager: retry platform=%s id=%s attempt=%s/%s next=%s error=%s",
                item.platform,
                item.id,
                attempts,
                max_attempts,
                next_at,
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
