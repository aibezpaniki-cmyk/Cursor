"""Image prompt generation for multiple aspect ratios."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import asdict, dataclass
from typing import Any

from taipu.logger import get_logger

SUPPORTED_ASPECT_RATIOS: tuple[str, ...] = ("16:9", "1:1", "9:16")


@dataclass(slots=True)
class ImagePrompt:
    """Prompt ready for an image generation model."""

    aspect_ratio: str
    prompt: str
    negative_prompt: str
    style: str
    platform_hint: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


_RATIO_FRAMING = {
    "16:9": "wide cinematic composition, landscape framing, blog hero image",
    "1:1": "centered square composition, social feed thumbnail, balanced subject",
    "9:16": "vertical mobile-first framing, story/reels composition, tall subject",
}


class ImagePromptGenerator:
    """Create image prompts for 16:9, 1:1, and 9:16 formats."""

    def __init__(self) -> None:
        self.logger = get_logger()

    def generate(
        self,
        *,
        title: str,
        text: str = "",
        topic: str = "",
        platform: str = "",
        ratios: Iterable[str] | None = None,
        style: str = "clean editorial photo-realism",
    ) -> list[ImagePrompt]:
        selected = list(ratios) if ratios is not None else list(SUPPORTED_ASPECT_RATIOS)
        subject = (title or "").strip() or "technology news concept"
        context = (text or "").strip()
        topic = (topic or "").strip() or "general"
        lead = context.split(".")[0].strip() if context else subject

        prompts: list[ImagePrompt] = []
        for ratio in selected:
            key = str(ratio).strip()
            if key not in SUPPORTED_ASPECT_RATIOS:
                self.logger.warning("ImagePromptGenerator: skip unsupported ratio=%s", key)
                continue
            framing = _RATIO_FRAMING[key]
            prompt = (
                f"{subject}. Theme: {topic}. Scene idea: {lead}. "
                f"{framing}. Style: {style}. High detail, no text overlays, "
                f"no watermarks, no logos."
            )
            if platform == "instagram" and key == "1:1":
                prompt += " Bright social-media friendly lighting."
            if platform == "instagram" and key == "9:16":
                prompt += " Optimized for Reels cover frame."
            if platform in {"wordpress", "dzen"} and key == "16:9":
                prompt += " Suitable as article cover."

            prompts.append(
                ImagePrompt(
                    aspect_ratio=key,
                    prompt=prompt,
                    negative_prompt=(
                        "text, watermark, logo, blurry, low quality, distorted faces, "
                        "extra limbs, cluttered UI"
                    ),
                    style=style,
                    platform_hint=platform,
                )
            )

        self.logger.info(
            "ImagePromptGenerator: platform=%s prompts=%s",
            platform or "*",
            len(prompts),
        )
        return prompts
