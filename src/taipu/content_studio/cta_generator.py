"""Call-to-action generation per platform."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from taipu.content_studio.platform_adapter import PlatformProfile
from taipu.logger import get_logger


@dataclass(slots=True)
class CTAResult:
    """Generated CTA with a quality score."""

    text: str
    style: str
    score: float
    platform: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


_CTA_BY_TONE: dict[str, list[str]] = {
    "conversational": [
        "Читать полностью →",
        "Что думаете? Напишите в комментариях.",
        "Сохраните, чтобы не потерять.",
    ],
    "editorial": [
        "Подробности — в материале.",
        "Читайте полный разбор.",
    ],
    "seo_article": [
        "Read the full article for implementation details.",
        "Subscribe for more practical guides.",
    ],
    "community": [
        "Делитесь мнением в комментариях.",
        "Репостните друзьям, кому это полезно.",
    ],
    "visual": [
        "Save this post for later 📌",
        "Double-tap if this was useful.",
        "Share with someone who needs this.",
    ],
    "social": [
        "Share your thoughts below.",
        "Tag a colleague who'd care.",
    ],
    "concise": [
        "Thoughts?",
        "Agree or disagree?",
    ],
    "punchy": [
        "RT if useful.",
        "Follow for more.",
    ],
    "business": [
        "What would you prioritize first?",
        "Comment with your approach.",
        "Connect if you're working on this.",
    ],
    "engaging": [
        "Drop a comment if you want a deeper dive.",
        "Which part should we cover next?",
    ],
    "neutral": [
        "Learn more at the link.",
        "Continue reading.",
    ],
}


class CTAGenerator:
    """Build platform-appropriate calls to action."""

    def __init__(self) -> None:
        self.logger = get_logger()

    def generate(
        self,
        profile: PlatformProfile,
        *,
        title: str = "",
        url: str = "",
    ) -> CTAResult:
        options = list(_CTA_BY_TONE.get(profile.tone_hint) or _CTA_BY_TONE["neutral"])
        text = options[0]
        if profile.name == "twitter" and url:
            # Keep CTA short; URL usually appended separately.
            text = "More ↓"
        if profile.name == "instagram":
            text = options[0]
        if profile.name == "linkedin":
            text = options[0]
        if profile.name == "wordpress" and url:
            text = f"Continue reading: {url}"

        score = self.score(text, profile)
        result = CTAResult(
            text=text,
            style=profile.tone_hint,
            score=score,
            platform=profile.name,
        )
        self.logger.info(
            "CTAGenerator: platform=%s score=%.1f",
            profile.name,
            score,
        )
        return result

    def score(self, cta: str, profile: PlatformProfile) -> float:
        text = (cta or "").strip()
        score = 50.0
        if not text:
            return 0.0
        length = len(text)
        if 12 <= length <= 80:
            score += 20
        elif length < 12:
            score -= 10
        elif length > 120:
            score -= 15
        action_words = (
            "read",
            "share",
            "comment",
            "save",
            "follow",
            "subscribe",
            "learn",
            "читать",
            "делит",
            "сохран",
            "подпис",
            "коммент",
        )
        lower = text.lower()
        if any(word in lower for word in action_words):
            score += 15
        if "?" in text and profile.tone_hint in {"business", "engaging", "community"}:
            score += 8
        if profile.emoji_level == "none" and any(ord(ch) > 10000 for ch in text):
            score -= 10
        return max(0.0, min(100.0, round(score, 1)))
