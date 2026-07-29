"""AI Content Studio — adapt one publication into multi-platform variants."""

from __future__ import annotations

from taipu.content_studio.content_calendar import CalendarSlot, ContentCalendar
from taipu.content_studio.content_manager import ContentManager, ContentVersion, StudioPackage
from taipu.content_studio.cta_generator import CTAGenerator, CTAResult
from taipu.content_studio.hashtag_generator import HashtagGenerator
from taipu.content_studio.headline_generator import HeadlineCandidate, HeadlineGenerator
from taipu.content_studio.image_prompt_generator import ImagePrompt, ImagePromptGenerator
from taipu.content_studio.platform_adapter import PLATFORM_PROFILES, PlatformAdapter
from taipu.content_studio.quality_optimizer import QualityOptimizer, QualityScorecard
from taipu.content_studio.seo_optimizer import SEOBundle, SEOOptimizer
from taipu.content_studio.style_adapter import StyleAdapter, StyleProfile

__all__ = [
    "CTAGenerator",
    "CTAResult",
    "CalendarSlot",
    "ContentCalendar",
    "ContentManager",
    "ContentVersion",
    "HashtagGenerator",
    "HeadlineCandidate",
    "HeadlineGenerator",
    "ImagePrompt",
    "ImagePromptGenerator",
    "PLATFORM_PROFILES",
    "PlatformAdapter",
    "QualityOptimizer",
    "QualityScorecard",
    "SEOBundle",
    "SEOOptimizer",
    "StudioPackage",
    "StyleAdapter",
    "StyleProfile",
]
