"""Типизированные ошибки публикации."""

from __future__ import annotations


class PublishError(Exception):
    """Базовая ошибка публикации.

    Attributes:
        retryable: можно ли повторить операцию.
    """

    def __init__(self, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.retryable = retryable


class AuthError(PublishError):
    """Ошибка авторизации (не retryable)."""

    def __init__(self, message: str) -> None:
        super().__init__(message, retryable=False)


class RateLimitError(PublishError):
    """Превышен лимит запросов (retryable)."""

    def __init__(self, message: str, *, retry_after: float | None = None) -> None:
        super().__init__(message, retryable=True)
        self.retry_after = retry_after


class TransientError(PublishError):
    """Временная сетевая/серверная ошибка (retryable)."""

    def __init__(self, message: str) -> None:
        super().__init__(message, retryable=True)
