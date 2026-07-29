"""URL normalization helpers for deduplication keys."""

from __future__ import annotations

from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

# Tracking / click-id query params stripped from dedup keys.
_TRACKING_PARAMS = frozenset(
    {
        "yclid",
        "fbclid",
        "gclid",
        "dclid",
        "mc_cid",
        "mc_eid",
        "igshid",
        "mkt_tok",
    }
)


def normalize_url(url: str) -> str:
    """
    Normalize ``url`` for use as a deduplication key.

    - Force ``https`` scheme (``http`` → ``https``; missing scheme → ``https``)
    - Lowercase host
    - Drop fragment
    - Drop tracking query params (``utm_*``, ``yclid``, ``fbclid``, ``gclid``, …)
    - Drop trailing slash on the path (except bare ``/``)
    """
    text = str(url or "").strip()
    if not text:
        return ""

    parsed = urlparse(text)
    if not parsed.scheme and not parsed.netloc:
        # urlparse("example.com/x") puts host in path — retry with scheme.
        parsed = urlparse(f"https://{text}")

    scheme = (parsed.scheme or "https").lower()
    if scheme == "http":
        scheme = "https"

    host = (parsed.hostname or "").lower()
    if not host:
        return text

    port = parsed.port
    netloc = host
    if port and not ((scheme == "https" and port == 443) or (scheme == "http" and port == 80)):
        netloc = f"{host}:{port}"

    path = parsed.path or ""
    if path != "/" and path.endswith("/"):
        path = path.rstrip("/")

    query_pairs = [
        (key, value)
        for key, value in parse_qsl(parsed.query, keep_blank_values=True)
        if key.lower() not in _TRACKING_PARAMS and not key.lower().startswith("utm_")
    ]
    query = urlencode(query_pairs, doseq=True)

    return urlunparse((scheme, netloc, path, "", query, ""))
