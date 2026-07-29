"""Platform profiles and structural adaptation."""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(slots=True)
class PlatformProfile:
    """Hard limits and structural preferences for one platform."""

    name: str
    display_name: str
    max_length: int
    preferred_length: int
    emoji_level: str  # none | low | medium | high
    hashtag_limit: int
    allow_links: bool = True
    structure: str = "paragraph"  # paragraph | bullets | caption | thread
    tone_hint: str = "neutral"
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


PLATFORM_PROFILES: dict[str, PlatformProfile] = {
    "telegram": PlatformProfile(
        name="telegram",
        display_name="Telegram",
        max_length=4000,
        preferred_length=900,
        emoji_level="medium",
        hashtag_limit=5,
        structure="paragraph",
        tone_hint="conversational",
    ),
    "dzen": PlatformProfile(
        name="dzen",
        display_name="Дзен",
        max_length=15000,
        preferred_length=2500,
        emoji_level="low",
        hashtag_limit=8,
        structure="paragraph",
        tone_hint="editorial",
    ),
    "wordpress": PlatformProfile(
        name="wordpress",
        display_name="WordPress",
        max_length=20000,
        preferred_length=3200,
        emoji_level="none",
        hashtag_limit=10,
        structure="article",
        tone_hint="seo_article",
    ),
    "vk": PlatformProfile(
        name="vk",
        display_name="VK",
        max_length=15000,
        preferred_length=1200,
        emoji_level="medium",
        hashtag_limit=10,
        structure="paragraph",
        tone_hint="community",
    ),
    "instagram": PlatformProfile(
        name="instagram",
        display_name="Instagram",
        max_length=2200,
        preferred_length=900,
        emoji_level="high",
        hashtag_limit=15,
        allow_links=False,
        structure="caption",
        tone_hint="visual",
    ),
    "facebook": PlatformProfile(
        name="facebook",
        display_name="Facebook",
        max_length=63206,
        preferred_length=1400,
        emoji_level="medium",
        hashtag_limit=5,
        structure="paragraph",
        tone_hint="social",
    ),
    "threads": PlatformProfile(
        name="threads",
        display_name="Threads",
        max_length=500,
        preferred_length=380,
        emoji_level="low",
        hashtag_limit=4,
        structure="thread",
        tone_hint="concise",
    ),
    "twitter": PlatformProfile(
        name="twitter",
        display_name="X",
        max_length=280,
        preferred_length=240,
        emoji_level="low",
        hashtag_limit=2,
        structure="tweet",
        tone_hint="punchy",
    ),
    "linkedin": PlatformProfile(
        name="linkedin",
        display_name="LinkedIn",
        max_length=3000,
        preferred_length=1100,
        emoji_level="none",
        hashtag_limit=5,
        structure="professional",
        tone_hint="business",
    ),
    "youtube_community": PlatformProfile(
        name="youtube_community",
        display_name="YouTube Community",
        max_length=5000,
        preferred_length=700,
        emoji_level="medium",
        hashtag_limit=5,
        structure="community",
        tone_hint="engaging",
    ),
}

# Alias
PLATFORM_PROFILES["x"] = PLATFORM_PROFILES["twitter"]

STUDIO_PLATFORMS: tuple[str, ...] = (
    "telegram",
    "dzen",
    "wordpress",
    "vk",
    "instagram",
    "facebook",
    "threads",
    "twitter",
    "linkedin",
    "youtube_community",
)


class BaseAdapter(ABC):
    """Abstract content adapter."""

    @abstractmethod
    def adapt(self, text: str, profile: PlatformProfile) -> str:
        raise NotImplementedError


class PlatformAdapter(BaseAdapter):
    """Adapt text length and structure to a platform profile."""

    def __init__(self) -> None:
        self._ws = re.compile(r"\s+")

    def profile(self, platform: str) -> PlatformProfile:
        key = (platform or "").strip().lower()
        if key not in PLATFORM_PROFILES:
            raise KeyError(f"Unknown studio platform: {platform}")
        return PLATFORM_PROFILES[key]

    def truncate(self, text: str, limit: int, ellipsis: str = "…") -> str:
        value = (text or "").strip()
        if limit <= 0 or len(value) <= limit:
            return value
        keep = max(1, limit - len(ellipsis))
        clipped = value[:keep].rstrip()
        if " " in clipped:
            clipped = clipped.rsplit(" ", 1)[0]
        return clipped.rstrip(".,;:-") + ellipsis

    def normalize(self, text: str) -> str:
        return self._ws.sub(" ", (text or "").strip())

    def structure_text(
        self,
        title: str,
        body: str,
        profile: PlatformProfile,
        *,
        url: str = "",
        cta: str = "",
    ) -> str:
        """Rebuild body according to platform structure rules."""
        clean_body = self.normalize(body)
        title = (title or "").strip()

        if profile.structure == "tweet":
            parts = [clean_body]
            if url and profile.allow_links:
                parts.append(url)
            return self.truncate(" ".join(p for p in parts if p).strip(), profile.max_length)

        if profile.structure == "caption":
            lines = []
            if title:
                lines.append(title)
                lines.append("")
            lines.append(clean_body)
            if cta:
                lines.append("")
                lines.append(cta)
            return self.truncate("\n".join(lines).strip(), profile.max_length)

        if profile.structure == "professional":
            lines = []
            if title:
                lines.append(title)
                lines.append("")
            lines.append(clean_body)
            lines.append("")
            lines.append("Key takeaways:")
            for sentence in re.split(r"(?<=[.!?])\s+", clean_body):
                sentence = sentence.strip()
                if len(sentence) < 40:
                    continue
                lines.append(f"• {self.truncate(sentence, 140)}")
                if sum(1 for line in lines if line.startswith("•")) >= 3:
                    break
            if cta:
                lines.append("")
                lines.append(cta)
            if url and profile.allow_links:
                lines.append("")
                lines.append(f"Read more: {url}")
            return self.truncate("\n".join(lines).strip(), profile.max_length)

        if profile.structure == "article":
            lines = []
            if title:
                lines.append(f"# {title}")
                lines.append("")
            paragraphs = [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()]
            if not paragraphs:
                paragraphs = [clean_body]
            lines.extend(paragraphs)
            if cta:
                lines.append("")
                lines.append(cta)
            return self.truncate("\n\n".join(lines).strip(), profile.max_length)

        if profile.structure == "thread":
            # Prefer a single dense chunk under Threads limit.
            lead = clean_body
            if title and title.lower() not in lead.lower():
                lead = f"{title}. {lead}"
            return self.truncate(lead, profile.max_length)

        # Default paragraph / community / editorial
        parts: list[str] = []
        if title and profile.name not in {"telegram"}:
            parts.append(title)
            parts.append("")
        if profile.name == "telegram" and title:
            parts.append(f"📰 {title}")
            parts.append("")
        parts.append(clean_body)
        if cta:
            parts.append("")
            parts.append(cta)
        if (
            url
            and profile.allow_links
            and profile.name
            in {
                "telegram",
                "vk",
                "facebook",
                "youtube_community",
                "dzen",
                "wordpress",
            }
        ):
            parts.append("")
            parts.append(url)
        text = "\n".join(parts).strip()
        preferred = min(profile.preferred_length, profile.max_length)
        if len(text) > preferred and profile.name in {"telegram", "vk", "facebook"}:
            text = self.truncate(text, preferred)
        return self.truncate(text, profile.max_length)

    def adapt(self, text: str, profile: PlatformProfile) -> str:
        return self.truncate(self.normalize(text), profile.max_length)
