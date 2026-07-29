"""Shared social media formatting helpers."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any

from taipu.publishers.base_publisher import PublishPayload

PLATFORM_LIMITS: dict[str, int] = {
    "instagram": 2200,
    "facebook": 63206,
    "threads": 500,
    "twitter": 280,
    "linkedin": 3000,
    "youtube_community": 5000,
}

_WORD_RE = re.compile(r"[a-zA-Zа-яА-ЯёЁ0-9]{3,}")
_STOP = frozenset(
    {
        "the",
        "and",
        "for",
        "with",
        "this",
        "that",
        "from",
        "are",
        "was",
        "were",
        "это",
        "как",
        "для",
        "что",
        "или",
        "при",
        "также",
        "после",
    }
)


@dataclass
class SocialPost:
    """Platform-adapted social publication payload."""

    platform: str
    format: str
    text: str
    caption: str = ""
    hashtags: list[str] = field(default_factory=list)
    images: list[str] = field(default_factory=list)
    alt_text: str = ""
    title: str = ""
    url: str = ""
    style: str = "default"
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @property
    def body_with_hashtags(self) -> str:
        tags = " ".join(self.hashtags)
        base = (self.caption or self.text or "").strip()
        if tags and tags not in base:
            return f"{base}\n\n{tags}".strip()
        return base


def truncate_text(text: str, limit: int, ellipsis: str = "…") -> str:
    """Hard-limit text length, preferring word boundaries."""
    value = (text or "").strip()
    if limit <= 0 or len(value) <= limit:
        return value
    keep = max(1, limit - len(ellipsis))
    clipped = value[:keep].rstrip()
    if " " in clipped:
        clipped = clipped.rsplit(" ", 1)[0]
    return clipped.rstrip(".,;:-") + ellipsis


def build_hashtags(
    payload: PublishPayload,
    *,
    limit: int = 8,
    prefix: str = "#",
) -> list[str]:
    """Create hashtags from tags, keywords, and frequent words."""
    candidates: list[str] = []
    for tag in payload.tags:
        candidates.append(str(tag))
    metadata = payload.metadata if isinstance(payload.metadata, dict) else {}
    for key in ("keywords", "hashtags"):
        raw = metadata.get(key) or []
        if isinstance(raw, list):
            candidates.extend(str(item) for item in raw)
        elif isinstance(raw, str) and raw.strip():
            candidates.extend(part.strip() for part in raw.split(","))

    research = metadata.get("research") if isinstance(metadata.get("research"), dict) else {}
    for item in research.get("keywords") or []:
        candidates.append(str(item))

    blob = f"{payload.title} {payload.summary} {payload.text}"
    for word in _WORD_RE.findall(blob.lower()):
        if word not in _STOP:
            candidates.append(word)

    seen: set[str] = set()
    hashtags: list[str] = []
    for item in candidates:
        cleaned = re.sub(r"[^\wа-яА-ЯёЁ]+", "", str(item), flags=re.UNICODE)
        if len(cleaned) < 3:
            continue
        key = cleaned.casefold()
        if key in seen:
            continue
        seen.add(key)
        hashtags.append(f"{prefix}{cleaned}")
        if len(hashtags) >= limit:
            break
    return hashtags


def select_images(payload: PublishPayload, *, max_images: int = 10) -> list[str]:
    """Pick image URLs from payload fields and metadata."""
    images: list[str] = []
    if payload.image:
        images.append(str(payload.image))
    metadata = payload.metadata if isinstance(payload.metadata, dict) else {}
    for key in ("images", "carousel", "gallery"):
        raw = metadata.get(key) or []
        if isinstance(raw, list):
            images.extend(str(item) for item in raw if str(item).strip())
        elif isinstance(raw, str) and raw.strip():
            images.append(raw.strip())
    seo = metadata.get("seo") if isinstance(metadata.get("seo"), dict) else {}
    if seo.get("image"):
        images.append(str(seo["image"]))
    research = metadata.get("research") if isinstance(metadata.get("research"), dict) else {}
    article = research.get("article") if isinstance(research.get("article"), dict) else {}
    for item in article.get("images") or []:
        if str(item).strip():
            images.append(str(item).strip())

    unique: list[str] = []
    seen: set[str] = set()
    for image in images:
        if image not in seen and image.startswith(("http://", "https://")):
            seen.add(image)
            unique.append(image)
        if len(unique) >= max_images:
            break
    return unique


def choose_instagram_format(images: list[str], metadata: dict[str, Any]) -> str:
    """Select Instagram format: single_image | carousel | reels | caption."""
    requested = str(metadata.get("instagram_format") or "").strip().lower()
    if requested in {"single_image", "carousel", "reels", "caption"}:
        return requested
    if metadata.get("reels") or metadata.get("video"):
        return "reels"
    if len(images) >= 2:
        return "carousel"
    if len(images) == 1:
        return "single_image"
    return "caption"


def linkedin_business_style(title: str, text: str, url: str) -> str:
    """Rewrite into a concise professional LinkedIn-style post."""
    body = (text or "").strip()
    headline = (title or "").strip()
    paragraphs = [part.strip() for part in re.split(r"\n\s*\n", body) if part.strip()]
    lead = paragraphs[0] if paragraphs else body
    lead = truncate_text(lead, 500)
    lines = []
    if headline:
        lines.append(headline)
        lines.append("")
    if lead:
        lines.append(lead)
    lines.append("")
    lines.append("Key takeaways:")
    bullets = []
    for sentence in re.split(r"(?<=[.!?])\s+", body):
        sentence = sentence.strip()
        if len(sentence) < 40:
            continue
        bullets.append(f"• {truncate_text(sentence, 140)}")
        if len(bullets) >= 3:
            break
    if not bullets and lead:
        bullets = [f"• {truncate_text(lead, 140)}"]
    lines.extend(bullets)
    if url:
        lines.append("")
        lines.append(f"Read more: {url}")
    lines.append("")
    lines.append("#Business #Insights")
    return "\n".join(lines).strip()


def adapt_for_platform(payload: PublishPayload, platform: str) -> SocialPost:
    """Adapt a generic payload into a platform-specific social post."""
    platform_key = platform.strip().lower()
    limit = PLATFORM_LIMITS.get(platform_key, 2000)
    images = select_images(payload)
    hashtags = build_hashtags(payload, limit=8 if platform_key != "twitter" else 3)
    title = payload.title or ""
    summary = payload.summary or ""
    source_text = summary or payload.text or title
    alt_text = truncate_text(title or summary or "Publication image", 100)
    metadata = dict(payload.metadata or {})

    if platform_key == "instagram":
        fmt = choose_instagram_format(images, metadata)
        caption = truncate_text(
            f"{title}\n\n{source_text}".strip() if title else source_text,
            limit,
        )
        return SocialPost(
            platform=platform_key,
            format=fmt,
            text=caption,
            caption=caption,
            hashtags=hashtags,
            images=images[:10],
            alt_text=alt_text,
            title=title,
            url=payload.url,
            style="instagram",
            metadata={"supports_reels": True},
        )

    if platform_key == "threads":
        # Long-form adaptation: prefer summary, then soft-split into thread-friendly chunk.
        adapted = summary or truncate_text(payload.text or title, limit)
        adapted = truncate_text(adapted, limit)
        return SocialPost(
            platform=platform_key,
            format="text",
            text=adapted,
            caption=adapted,
            hashtags=hashtags[:5],
            images=images[:1],
            alt_text=alt_text,
            title=title,
            url=payload.url,
            style="threads_longform",
        )

    if platform_key == "twitter":
        # Auto-shorten for X.
        core = summary or title or payload.text
        room = max(40, limit - 24)
        shortened = truncate_text(core, room)
        if payload.url and len(shortened) + len(payload.url) + 1 <= limit:
            shortened = f"{shortened} {payload.url}".strip()
        return SocialPost(
            platform=platform_key,
            format="tweet",
            text=truncate_text(shortened, limit),
            caption=truncate_text(shortened, limit),
            hashtags=hashtags[:2],
            images=images[:4],
            alt_text=alt_text,
            title=title,
            url=payload.url,
            style="x_short",
        )

    if platform_key == "linkedin":
        text = linkedin_business_style(title, payload.text or summary, payload.url)
        text = truncate_text(text, limit)
        return SocialPost(
            platform=platform_key,
            format="professional_update",
            text=text,
            caption=text,
            hashtags=hashtags[:5],
            images=images[:1],
            alt_text=alt_text,
            title=title,
            url=payload.url,
            style="business",
        )

    if platform_key == "facebook":
        text = truncate_text(
            f"{title}\n\n{source_text}\n\n{payload.url}".strip(),
            limit,
        )
        return SocialPost(
            platform=platform_key,
            format="post",
            text=text,
            caption=text,
            hashtags=hashtags,
            images=images[:10],
            alt_text=alt_text,
            title=title,
            url=payload.url,
            style="facebook",
        )

    if platform_key == "youtube_community":
        text = truncate_text(
            f"{title}\n\n{source_text}\n\n{payload.url}".strip(),
            limit,
        )
        return SocialPost(
            platform=platform_key,
            format="community_post",
            text=text,
            caption=text,
            hashtags=hashtags[:5],
            images=images[:1],
            alt_text=alt_text,
            title=title,
            url=payload.url,
            style="youtube_community",
        )

    text = truncate_text(source_text, limit)
    return SocialPost(
        platform=platform_key,
        format="generic",
        text=text,
        caption=text,
        hashtags=hashtags,
        images=images,
        alt_text=alt_text,
        title=title,
        url=payload.url,
    )
