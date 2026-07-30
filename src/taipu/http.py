"""Shared HTTP session helpers."""

from __future__ import annotations

from urllib3.util.retry import Retry

# HTTPAdapter retries apply to safe/idempotent GET only.
# POST must never be auto-retried; callers own their retry semantics.
GET_RETRY = Retry(
    total=3,
    connect=3,
    read=3,
    status=3,
    backoff_factor=0.5,
    status_forcelist=(500, 502, 503, 504),
    allowed_methods=frozenset({"GET"}),
    raise_on_status=False,
)
