"""ContentManager — orchestrate multi-platform content adaptation."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import asdict, dataclass, field
from typing import Any

from taipu.content_studio.content_calendar import ContentCalendar
from taipu.content_studio.cta_generator import CTAGenerator, CTAResult
from taipu.content_studio.hashtag_generator import HashtagGenerator
from taipu.content_studio.headline_generator import HeadlineCandidate, HeadlineGenerator
from taipu.content_studio.image_prompt_generator import ImagePromptGenerator
from taipu.content_studio.platform_adapter import (
    STUDIO_PLATFORMS,
    PlatformAdapter,
    PlatformProfile,
)
from taipu.content_studio.quality_optimizer import QualityOptimizer
from taipu.content_studio.seo_optimizer import SEOBundle, SEOOptimizer
from taipu.content_studio.style_adapter import StyleAdapter
from taipu.logger import get_logger


@dataclass(slots=True)
class ContentVersion:
    """One platform-ready content variant."""

    platform: str
    title: str
    text: str
    headline: str
    hashtags: list[str] = field(default_factory=list)
    cta: str = ""
    seo: dict[str, Any] = field(default_factory=dict)
    style: dict[str, Any] = field(default_factory=dict)
    image_prompts: list[dict[str, Any]] = field(default_factory=list)
    quality: dict[str, Any] = field(default_factory=dict)
    length_limit: int = 0
    char_count: int = 0
    structure: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class StudioPackage:
    """Full Content Studio output for one source publication."""

    source_title: str
    source_url: str
    topic: str
    versions: dict[str, ContentVersion] = field(default_factory=dict)
    headlines: list[dict[str, Any]] = field(default_factory=list)
    calendar: list[dict[str, Any]] = field(default_factory=list)
    # Heuristic engagement score without training on live CTR data.
    ctr_heuristic_score: float = 0.0
    headline_score: float = 0.0
    cta_score: float = 0.0
    recommendations: list[str] = field(default_factory=list)
    analytics: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["versions"] = {
            key: value.to_dict() if isinstance(value, ContentVersion) else value
            for key, value in self.versions.items()
        }
        return payload


class ContentManager:
    """
    Receive one ready publication and create platform-adapted versions.

    Platforms: Telegram, Дзен, WordPress, VK, Instagram, Facebook,
    Threads, X, LinkedIn, YouTube Community.
    """

    def __init__(
        self,
        *,
        platforms: Iterable[str] | None = None,
        enabled: bool = True,
        calendar_frequency: str = "standard",
    ) -> None:
        self.logger = get_logger()
        self.enabled = bool(enabled)
        self.calendar_frequency = calendar_frequency
        self.platforms = (
            tuple(p for p in (platforms or STUDIO_PLATFORMS) if p in STUDIO_PLATFORMS or p == "x")
            or STUDIO_PLATFORMS
        )

        self.platform_adapter = PlatformAdapter()
        self.style_adapter = StyleAdapter()
        self.headline_generator = HeadlineGenerator()
        self.hashtag_generator = HashtagGenerator()
        self.cta_generator = CTAGenerator()
        self.image_prompt_generator = ImagePromptGenerator()
        self.seo_optimizer = SEOOptimizer()
        self.quality_optimizer = QualityOptimizer()
        self.content_calendar = ContentCalendar()

        self.last_package: StudioPackage | None = None
        self._packages_built = 0
        self._versions_built = 0
        self._ctr_scores: list[float] = []
        self._headline_scores: list[float] = []
        self._cta_scores: list[float] = []
        self._recommendation_counts: list[int] = []

    def adapt(self, publication: Any) -> StudioPackage:
        """Create all platform versions from a Publication-like object."""
        if not self.enabled:
            empty = StudioPackage(
                source_title=str(getattr(publication, "title", "") or ""),
                source_url=str(getattr(publication, "url", "") or ""),
                topic="",
                recommendations=["Content Studio disabled"],
            )
            self.last_package = empty
            return empty

        title = str(getattr(publication, "title", "") or "").strip()
        text = str(getattr(publication, "text", "") or "").strip()
        url = str(getattr(publication, "url", "") or "").strip()
        tags = [str(t) for t in (getattr(publication, "tags", None) or []) if str(t).strip()]
        metadata = getattr(publication, "metadata", None)
        meta = dict(metadata) if isinstance(metadata, dict) else {}
        summary = str(meta.get("summary", "") or "").strip()
        topic = str(meta.get("topic", "") or (tags[0] if tags else "general"))

        headlines = self.headline_generator.generate(title, text, topic=topic, limit=5)
        best_headline = (
            headlines[0]
            if headlines
            else HeadlineCandidate(
                text=title or "Untitled",
                ctr_score=40.0,
                style="fallback",
                reasons=[],
            )
        )
        seo = self.seo_optimizer.optimize(
            title=best_headline.text,
            text=text,
            summary=summary,
            tags=tags,
            url=url,
        )

        versions: dict[str, ContentVersion] = {}
        recommendations: list[str] = []
        cta_scores: list[float] = []

        for platform in self.platforms:
            key = "twitter" if platform == "x" else platform
            if key in versions:
                continue
            version = self._adapt_platform(
                platform=key,
                title=title,
                text=text,
                summary=summary,
                url=url,
                tags=tags,
                topic=topic,
                headline=best_headline,
                seo=seo,
                keywords=seo.keywords,
            )
            versions[key] = version
            cta_scores.append(float(version.quality.get("cta_quality", 0) or 0))
            for tip in version.quality.get("recommendations") or []:
                if tip not in recommendations:
                    recommendations.append(str(tip))

        calendar = self.content_calendar.build(
            versions.keys(),
            topic=topic,
            frequency=self.calendar_frequency,
        )

        avg_cta = round(sum(cta_scores) / len(cta_scores), 1) if cta_scores else 0.0
        package = StudioPackage(
            source_title=title,
            source_url=url,
            topic=topic,
            versions=versions,
            headlines=[item.to_dict() for item in headlines],
            calendar=[item.to_dict() for item in calendar],
            ctr_heuristic_score=best_headline.ctr_score,
            headline_score=best_headline.ctr_score,
            cta_score=avg_cta,
            recommendations=recommendations[:12],
            analytics={
                "versions": len(versions),
                "platforms": list(versions.keys()),
                "ctr_heuristic_score": best_headline.ctr_score,
                "headline_score": best_headline.ctr_score,
                "cta_score": avg_cta,
                "avg_quality": round(
                    sum(float(v.quality.get("overall", 0) or 0) for v in versions.values())
                    / max(1, len(versions)),
                    1,
                ),
            },
        )

        self.last_package = package
        self._packages_built += 1
        self._versions_built += len(versions)
        self._ctr_scores.append(package.ctr_heuristic_score)
        self._headline_scores.append(package.headline_score)
        self._cta_scores.append(package.cta_score)
        self._recommendation_counts.append(len(package.recommendations))

        self.logger.info(
            "ContentManager: url=%s versions=%s ctr=%.1f recommendations=%s",
            url,
            len(versions),
            package.ctr_heuristic_score,
            len(package.recommendations),
        )
        return package

    def adapt_to_metadata(self, publication: Any) -> dict[str, Any]:
        """Adapt and store package under publication.metadata['content_studio']."""
        package = self.adapt(publication)
        payload = package.to_dict()
        metadata = getattr(publication, "metadata", None)
        if not isinstance(metadata, dict):
            try:
                publication.metadata = {}
                metadata = publication.metadata
            except Exception:  # noqa: BLE001
                return payload
        metadata["content_studio"] = payload
        return payload

    def _adapt_platform(
        self,
        *,
        platform: str,
        title: str,
        text: str,
        summary: str,
        url: str,
        tags: list[str],
        topic: str,
        headline: HeadlineCandidate,
        seo: SEOBundle,
        keywords: list[str],
    ) -> ContentVersion:
        profile: PlatformProfile = self.platform_adapter.profile(platform)
        source_body = summary or text or title
        styled, style_profile = self.style_adapter.apply(
            source_body,
            profile,
            title=title,
        )
        cta: CTAResult = self.cta_generator.generate(profile, title=title, url=url)
        structured = self.platform_adapter.structure_text(
            headline.text or title,
            styled,
            profile,
            url=url,
            cta=cta.text,
        )
        hashtags = self.hashtag_generator.generate(
            title=headline.text or title,
            text=structured,
            tags=tags,
            topic=topic,
            keywords=keywords,
            limit=profile.hashtag_limit,
        )
        # Append hashtags for caption-oriented platforms.
        final_text = structured
        if hashtags and profile.structure in {"caption", "community", "paragraph"}:
            tag_line = " ".join(hashtags)
            if tag_line not in final_text:
                candidate = f"{final_text}\n\n{tag_line}".strip()
                final_text = self.platform_adapter.truncate(candidate, profile.max_length)

        image_prompts = self.image_prompt_generator.generate(
            title=headline.text or title,
            text=final_text,
            topic=topic,
            platform=platform,
        )
        # Prefer platform-relevant ratios.
        if platform == "instagram":
            image_prompts = [
                p for p in image_prompts if p.aspect_ratio in {"1:1", "9:16"}
            ] or image_prompts
        elif platform in {"wordpress", "dzen"}:
            image_prompts = [p for p in image_prompts if p.aspect_ratio == "16:9"] or image_prompts

        quality = self.quality_optimizer.evaluate(
            title=headline.text or title,
            text=final_text,
            cta=cta.text,
            keywords=keywords,
            source_text=text,
            headline_ctr=headline.ctr_score,
            cta_score=cta.score,
        )

        platform_seo = seo.to_dict()
        if platform == "twitter":
            platform_seo["title"] = self.platform_adapter.truncate(
                platform_seo.get("title", ""), 70
            )

        return ContentVersion(
            platform=platform,
            title=headline.text or title,
            text=final_text,
            headline=headline.text or title,
            hashtags=hashtags,
            cta=cta.text,
            seo=platform_seo,
            style=style_profile.to_dict(),
            image_prompts=[item.to_dict() for item in image_prompts],
            quality=quality.to_dict(),
            length_limit=profile.max_length,
            char_count=len(final_text),
            structure=profile.structure,
            metadata={
                "display_name": profile.display_name,
                "emoji_level": profile.emoji_level,
                "allow_links": profile.allow_links,
            },
        )

    def stats(self) -> dict[str, Any]:
        """Analytics → Content Studio section payload."""

        def _avg(values: list[float]) -> float:
            return round(sum(values) / len(values), 2) if values else 0.0

        last = self.last_package
        return {
            "enabled": self.enabled,
            "packages": self._packages_built,
            "versions": self._versions_built,
            "platforms": list(self.platforms),
            "ctr_heuristic_score": _avg(self._ctr_scores)
            or (last.ctr_heuristic_score if last else 0.0),
            "headline_score": _avg(self._headline_scores) or (last.headline_score if last else 0.0),
            "cta_score": _avg(self._cta_scores) or (last.cta_score if last else 0.0),
            "recommendations": list(last.recommendations) if last else [],
            "recommendation_rate": _avg([float(x) for x in self._recommendation_counts]),
            "last": last.analytics if last else {},
        }
