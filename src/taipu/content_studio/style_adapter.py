"""Style and emoji adaptation per platform."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Any

from taipu.content_studio.platform_adapter import PlatformProfile


@dataclass(slots=True)
class StyleProfile:
    """Resolved style choices for a platform version."""

    tone: str
    emoji_level: str
    formality: str
    emoji_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


_EMOJI_POOL = {
    "high": ["✨", "🔥", "💡", "🚀", "📌", "👀"],
    "medium": ["📌", "💡", "🔎"],
    "low": ["•"],
    "none": [],
}

_CASUAL_REPLACEMENTS = (
    (r"\bfurthermore\b", "also"),
    (r"\btherefore\b", "so"),
    (r"\butilize\b", "use"),
    (r"\bТаким образом\b", "Итак"),
    (r"\bСледовательно\b", "Значит"),
)

_BUSINESS_REPLACEMENTS = (
    (r"!{2,}", "."),
    (r"\bwow\b", "notable"),
    (r"\bкруто\b", "существенно"),
    (r"\bomg\b", ""),
)


class StyleAdapter:
    """Adapt tone and emoji density to the platform profile."""

    def apply(
        self,
        text: str,
        profile: PlatformProfile,
        *,
        title: str = "",
    ) -> tuple[str, StyleProfile]:
        body = (text or "").strip()
        tone = profile.tone_hint
        formality = "formal" if tone in {"business", "seo_article", "editorial"} else "casual"

        if formality == "formal":
            for pattern, repl in _BUSINESS_REPLACEMENTS:
                body = re.sub(pattern, repl, body, flags=re.IGNORECASE)
            body = re.sub(r"\s{2,}", " ", body).strip()
        else:
            for pattern, repl in _CASUAL_REPLACEMENTS:
                body = re.sub(pattern, repl, body, flags=re.IGNORECASE)

        emoji_level = profile.emoji_level
        emoji_count = 0
        if emoji_level in {"low", "medium", "high"} and body:
            pool = _EMOJI_POOL[emoji_level]
            if pool and emoji_level == "high":
                # Sprinkle a few emojis for Instagram-like captions.
                prefix = " ".join(pool[:2])
                body = f"{prefix} {body}"
                emoji_count = 2
            elif pool and emoji_level == "medium" and not any(ch in body for ch in "📌💡🔎📰"):
                body = f"{pool[0]} {body}"
                emoji_count = 1

        if tone == "punchy":
            body = re.sub(r"\s+", " ", body).strip()
            # Prefer shorter sentences.
            sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", body) if s.strip()]
            if len(sentences) > 2:
                body = " ".join(sentences[:2])

        style = StyleProfile(
            tone=tone,
            emoji_level=emoji_level,
            formality=formality,
            emoji_count=emoji_count,
        )
        return body, style
