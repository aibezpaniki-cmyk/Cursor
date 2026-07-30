"""Publication schedule / content calendar helpers."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from taipu.logger import get_logger

# Local-hour preferences (UTC-oriented defaults) by platform.
BEST_HOURS: dict[str, tuple[int, ...]] = {
    "telegram": (9, 13, 18),
    "dzen": (10, 14, 19),
    "wordpress": (8, 11, 16),
    "vk": (12, 17, 20),
    "instagram": (11, 15, 20),
    "facebook": (9, 13, 19),
    "threads": (10, 14, 18),
    "twitter": (8, 12, 17),
    "linkedin": (8, 12, 17),
    "youtube_community": (12, 16, 21),
}


@dataclass(slots=True)
class CalendarSlot:
    """One scheduled publication slot."""

    platform: str
    topic: str
    scheduled_at: str
    local_hour: int
    reason: str
    frequency_hint: str = "standard"
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class ContentCalendar:
    """
    Build a publication schedule.

    Considers platform, topic, frequency, and best posting hours.
    """

    def __init__(self) -> None:
        self.logger = get_logger()

    def build(
        self,
        platforms: Iterable[str],
        *,
        topic: str = "",
        frequency: str = "standard",
        start_at: datetime | None = None,
        days: int = 7,
    ) -> list[CalendarSlot]:
        """
        Create slots across ``days``.

        frequency:
          - light: ~1 post / platform / week
          - standard: ~3 posts / platform / week
          - dense: daily per platform
        """
        start = start_at or datetime.now(UTC)
        if start.tzinfo is None:
            start = start.replace(tzinfo=UTC)

        per_week = {"light": 1, "standard": 3, "dense": 7}.get(frequency, 3)
        slots: list[CalendarSlot] = []
        platform_list = [str(p).strip().lower() for p in platforms if str(p).strip()]

        for index, platform in enumerate(platform_list):
            hours = BEST_HOURS.get(platform, (10, 15, 19))
            # Spread platforms across the week.
            for n in range(per_week):
                day_offset = (index + n * max(1, days // per_week)) % max(1, days)
                hour = hours[n % len(hours)]
                when = (start + timedelta(days=day_offset)).replace(
                    hour=hour,
                    minute=0,
                    second=0,
                    microsecond=0,
                )
                slots.append(
                    CalendarSlot(
                        platform=platform,
                        topic=topic or "general",
                        scheduled_at=when.isoformat(),
                        local_hour=hour,
                        reason=f"best hour {hour}:00 for {platform}",
                        frequency_hint=frequency,
                        metadata={"day_offset": day_offset},
                    )
                )

        slots.sort(key=lambda item: item.scheduled_at)
        self.logger.info(
            "ContentCalendar: platforms=%s slots=%s frequency=%s",
            len(platform_list),
            len(slots),
            frequency,
        )
        return slots
