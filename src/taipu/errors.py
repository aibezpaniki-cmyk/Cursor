"""Typed publication errors."""

from __future__ import annotations


class PublishError(Exception):
    """Base publication error.

    Attributes:
        retryable: whether the operation may be retried safely.
    """

    def __init__(self, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.retryable = retryable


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
