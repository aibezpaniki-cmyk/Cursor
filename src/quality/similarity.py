"""Text similarity helpers based on difflib."""

from __future__ import annotations

from difflib import SequenceMatcher


def normalize_for_similarity(text: str) -> str:
    """Lowercase and collapse whitespace for stable comparisons."""
    return " ".join((text or "").lower().split())


def similarity_ratio(left: str, right: str) -> float:
    """
    Return similarity ratio in range ``[0.0, 1.0]``.

    Uses ``difflib.SequenceMatcher`` on normalized strings.
    """
    a = normalize_for_similarity(left)
    b = normalize_for_similarity(right)
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a, b).ratio()


def is_similar(left: str, right: str, threshold: float = 0.9) -> bool:
    """Return True when similarity is strictly above ``threshold``."""
    return similarity_ratio(left, right) > float(threshold)


def uniqueness_percent(text: str, corpus: list[str]) -> float:
    """
    Estimate uniqueness of ``text`` against ``corpus``.

    ``100`` means fully unique, ``0`` means identical to some item.
    """
    if not corpus:
        return 100.0
    max_ratio = 0.0
    for item in corpus:
        max_ratio = max(max_ratio, similarity_ratio(text, item))
    return max(0.0, round((1.0 - max_ratio) * 100.0, 2))
