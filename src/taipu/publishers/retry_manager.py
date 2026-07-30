"""RetryManager — exponential backoff for publication queue jobs."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from taipu.errors import PublishError, RateLimitError, SendUncertainError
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

    ``SendUncertainError`` (POST read-timeout / mid-send abort) uses status
    ``unknown`` with at most one automatic retry, then ``needs_manual_review``.
    Lifetime budget ``max_total_attempts`` (default 10) is never reset by
    ``drain_retries``.
    """

    # First failure → unknown; one more attempt; then needs_manual_review.
    UNCERTAIN_MAX_ATTEMPTS = 2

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
        uncertain: bool = False,
        exc: BaseException | None = None,
    ) -> str:
        """
        Update queue item after a failed publish.

        Returns the resulting status, one of:
        ``retry``, ``failed``, ``failed_permanent``, ``unknown``,
        ``needs_manual_review``.

        - Non-retryable errors (``AuthError``, 4xx, empty/too-long text) →
          ``failed_permanent``.
        - Retryable errors within ``max_attempts`` → ``retry``.
        - Retryable errors after exhausting ``max_attempts`` → ``failed``
          (eligible for manual ``drain_retries``).
        - ``SendUncertainError``: if ``attempts`` (after increment) is still
          ``< UNCERTAIN_MAX_ATTEMPTS`` → ``unknown`` (one retry). If
          ``attempts >= UNCERTAIN_MAX_ATTEMPTS`` already (e.g. prior cycle
          raised attempts without an uncertain retry slot left) →
          ``needs_manual_review`` with **no** further uncertain retry.
        - When ``total_attempts`` reaches ``max_total_attempts`` →
          ``needs_manual_review`` **before** the retryable / uncertain branches.
          A non-retryable error (e.g. HTTP 401) at that point still lands in
          manual review, not ``failed_permanent`` — operators should treat this
          as an exhausted lifetime budget, not as auth/duplicate triage.
        """
        if exc is not None and isinstance(exc, PublishError):
            retryable = bool(exc.retryable)
            uncertain = bool(getattr(exc, "uncertain", False)) or isinstance(
                exc, SendUncertainError
            )
            if isinstance(exc, RateLimitError) and exc.retry_after is not None:
                retry_after = float(exc.retry_after)

        attempts = int(item.attempts) + 1
        total_attempts = int(item.total_attempts) + 1
        max_attempts = int(item.max_attempts or self.max_attempts)
        max_total = int(item.max_total_attempts or 10)

        if total_attempts >= max_total:
            budget_reason = (
                f"lifetime attempt budget exhausted "
                f"(total_attempts={total_attempts}/{max_total}); "
                "not auth/duplicate triage — check token or re-queue manually"
            )
            self.queue.mark_needs_manual_review(
                item.id,
                attempts=attempts,
                error=f"{error} ({budget_reason})",
                duration=duration,
                total_attempts=total_attempts,
            )
            self.logger.error(
                "RetryManager: needs_manual_review (total budget) platform=%s "
                "id=%s total_attempts=%s/%s error=%s",
                item.platform,
                item.id,
                total_attempts,
                max_total,
                error,
            )
            return "needs_manual_review"

        if uncertain:
            if attempts < self.UNCERTAIN_MAX_ATTEMPTS:
                next_at = self.next_retry_at(attempts, retry_after=retry_after)
                self.queue.mark_unknown(
                    item.id,
                    attempts=attempts,
                    next_retry_at=next_at,
                    error=error,
                    duration=duration,
                    total_attempts=total_attempts,
                )
                self.logger.warning(
                    "RetryManager: uncertain send platform=%s id=%s attempt=%s "
                    "next=%s error=%s (possible duplicate)",
                    item.platform,
                    item.id,
                    attempts,
                    next_at,
                    error,
                )
                return "unknown"

            self.queue.mark_needs_manual_review(
                item.id,
                attempts=attempts,
                error=error,
                duration=duration,
                total_attempts=total_attempts,
            )
            self.logger.error(
                "RetryManager: needs_manual_review platform=%s id=%s attempts=%s "
                "error=%s (possible duplicate; no further auto-retry)",
                item.platform,
                item.id,
                attempts,
                error,
            )
            return "needs_manual_review"

        if not retryable:
            self.queue.mark_failed_permanent(
                item.id,
                attempts=attempts,
                error=error,
                duration=duration,
                total_attempts=total_attempts,
            )
            self.logger.error(
                "RetryManager: failed_permanent platform=%s id=%s error=%s",
                item.platform,
                item.id,
                error,
            )
            return "failed_permanent"

        if attempts < max_attempts:
            next_at = self.next_retry_at(attempts, retry_after=retry_after)
            self.queue.mark_retry(
                item.id,
                attempts=attempts,
                next_retry_at=next_at,
                error=error,
                duration=duration,
                total_attempts=total_attempts,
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
            total_attempts=total_attempts,
        )
        self.logger.error(
            "RetryManager: failed (attempts exhausted) platform=%s id=%s attempts=%s error=%s",
            item.platform,
            item.id,
            attempts,
            error,
        )
        return "failed"
