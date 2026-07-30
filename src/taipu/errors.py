"""Typed publication errors."""

from __future__ import annotations


class PublishError(Exception):
    """Base publication error.

    Attributes:
        retryable: whether the operation may be retried safely.
        uncertain: True when the remote side may have accepted the send
            (e.g. POST timeout) — queue must treat retries carefully.
    """

    def __init__(
        self,
        message: str,
        *,
        retryable: bool = False,
        uncertain: bool = False,
    ) -> None:
        super().__init__(message)
        self.retryable = retryable
        self.uncertain = uncertain


class AuthError(PublishError):
    """Authentication / authorization failure (not retryable)."""

    def __init__(self, message: str) -> None:
        super().__init__(message, retryable=False)


class RateLimitError(PublishError):
    """Rate limit exceeded (retryable)."""

    def __init__(self, message: str, *, retry_after: float | None = None) -> None:
        super().__init__(message, retryable=True)
        self.retry_after = retry_after


class TransientError(PublishError):
    """Transient network / server failure (retryable)."""

    def __init__(self, message: str) -> None:
        super().__init__(message, retryable=True)


class SendUncertainError(PublishError):
    """POST timed out or the connection dropped mid-send.

    Telegram may have accepted the message; automatic retries risk duplicates.
    ``retryable=True`` and ``uncertain=True`` — the queue allows at most one
    retry, then moves the job to ``needs_manual_review``.
    """

    def __init__(self, message: str) -> None:
        super().__init__(message, retryable=True, uncertain=True)


class ProviderError(Exception):
    """Base AI provider error."""


class ProviderAuthError(ProviderError):
    """Authentication / authorization failure — skip provider for the rest of the run."""


class ProviderRateLimitError(ProviderError):
    """Rate limit exceeded — respect ``retry_after`` then try the next provider."""

    def __init__(self, message: str, *, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


class ProviderTransientError(ProviderError):
    """Transient network / server failure — try the next provider."""


class ProviderPermanentError(ProviderError):
    """Non-retryable client/request error — skip provider for the rest of the run."""
