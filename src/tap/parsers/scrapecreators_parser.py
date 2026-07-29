"""ScrapeCreatorsParser — ScrapeCreators social/media API."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlparse

import requests

from tap.parsers.base_parser import BaseParser, ParsedArticle, ParserError


class ScrapeCreatorsParser(BaseParser):
    """
    Fetch public social/media content via ScrapeCreators.

    Routes the URL to a platform-specific endpoint. Unsupported hosts
    raise ``ParserError`` so ``ParserManager`` can fall back.
    """

    name = "scrapecreators"
    DEFAULT_BASE = "https://api.scrapecreators.com"

    ROUTES: tuple[tuple[re.Pattern[str], str], ...] = (
        (re.compile(r"(^|\.)instagram\.com$", re.I), "/v1/instagram/post"),
        (re.compile(r"(^|\.)tiktok\.com$", re.I), "/v2/tiktok/video"),
        (re.compile(r"(^|\.)youtube\.com$|(^|\.)youtu\.be$", re.I), "/v1/youtube/video"),
        (re.compile(r"(^|\.)twitter\.com$|(^|\.)x\.com$", re.I), "/v1/twitter/tweet"),
        (re.compile(r"(^|\.)reddit\.com$", re.I), "/v1/reddit/post"),
        (re.compile(r"(^|\.)threads\.net$", re.I), "/v1/threads/post"),
        (re.compile(r"(^|\.)facebook\.com$|(^|\.)fb\.watch$", re.I), "/v1/facebook/post"),
        (re.compile(r"(^|\.)linkedin\.com$", re.I), "/v1/linkedin/post"),
        (re.compile(r"(^|\.)pinterest\.com$", re.I), "/v1/pinterest/pin"),
    )

    def is_ready(self) -> bool:
        return self.enabled and bool(self.api_key)

    def parse(self, url: str) -> ParsedArticle:
        if not self.is_ready():
            raise ParserError("ScrapeCreatorsParser is disabled or missing api_key")
        target = (url or "").strip()
        if not target:
            raise ParserError("ScrapeCreatorsParser: empty url")

        endpoint_path = self._route_for(target)
        if not endpoint_path:
            raise ParserError(
                f"ScrapeCreatorsParser: unsupported host for url={target}"
            )

        base = (self.base_url or self.DEFAULT_BASE).rstrip("/")
        endpoint = f"{base}{endpoint_path}"
        headers = {
            "x-api-key": self.api_key,
            "Content-Type": "application/json",
        }
        try:
            response = requests.get(
                endpoint,
                headers=headers,
                params={"url": target},
                timeout=self.timeout,
            )
        except requests.RequestException as exc:
            raise ParserError(f"ScrapeCreatorsParser request failed: {exc}") from exc

        if response.status_code >= 400:
            raise ParserError(
                f"ScrapeCreatorsParser HTTP {response.status_code}: "
                f"{response.text[:300]}"
            )

        try:
            body = response.json()
        except ValueError as exc:
            raise ParserError(f"ScrapeCreatorsParser invalid JSON: {exc}") from exc

        article = self._to_article(target, body, endpoint_path)
        if not article.content.strip() and not article.title.strip():
            raise ParserError("ScrapeCreatorsParser: empty content")
        return article

    def _route_for(self, url: str) -> str | None:
        host = urlparse(url).netloc.lower()
        if host.startswith("www."):
            host = host[4:]
        for pattern, path in self.ROUTES:
            if pattern.search(host):
                return path
        return None

    def _to_article(
        self,
        url: str,
        body: Any,
        endpoint_path: str,
    ) -> ParsedArticle:
        data = body if isinstance(body, dict) else {}
        # Some endpoints wrap payload
        for key in ("data", "post", "video", "tweet", "item"):
            nested = data.get(key)
            if isinstance(nested, dict):
                data = {**data, **nested}

        title = str(
            data.get("title")
            or data.get("text")
            or data.get("caption")
            or data.get("description")
            or ""
        ).strip()
        content = str(
            data.get("description")
            or data.get("caption")
            or data.get("text")
            or data.get("content")
            or data.get("transcript")
            or title
        ).strip()
        author = str(
            data.get("author")
            or data.get("username")
            or data.get("handle")
            or _dig(data, "author", "username")
            or _dig(data, "user", "username")
            or ""
        ).strip()
        published_at = str(
            data.get("published_at")
            or data.get("createTime")
            or data.get("create_time")
            or data.get("timestamp")
            or data.get("date")
            or ""
        ).strip()
        language = str(data.get("language") or data.get("lang") or "").strip()

        images: list[str] = []
        for key in (
            "image",
            "thumbnail",
            "cover",
            "display_url",
            "thumbnail_url",
            "media_url",
        ):
            value = data.get(key)
            if isinstance(value, str) and value.strip():
                images.append(value.strip())
        media = data.get("media") or data.get("images") or []
        if isinstance(media, list):
            for item in media:
                if isinstance(item, str) and item.strip():
                    images.append(item.strip())
                elif isinstance(item, dict):
                    for key in ("url", "image", "thumbnail"):
                        value = item.get(key)
                        if isinstance(value, str) and value.strip():
                            images.append(value.strip())
                            break

        if not language:
            language = _guess_language(f"{title} {content}")

        return ParsedArticle(
            title=title[:300] if title else "",
            content=content,
            author=author,
            published_at=str(published_at),
            language=language,
            url=url,
            images=_unique(images),
            metadata={
                "parser": self.name,
                "endpoint": endpoint_path,
                "platform": endpoint_path.strip("/").split("/")[1]
                if "/" in endpoint_path
                else "",
            },
        )


def _dig(data: dict[str, Any], *keys: str) -> Any:
    current: Any = data
    for key in keys:
        if not isinstance(current, dict):
            return None
        current = current.get(key)
    return current


def _unique(values: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for value in values:
        if value not in seen:
            seen.add(value)
            out.append(value)
    return out


def _guess_language(text: str) -> str:
    cyr = sum(1 for ch in text if "а" <= ch.lower() <= "я" or ch.lower() == "ё")
    lat = sum(1 for ch in text if "a" <= ch.lower() <= "z")
    total = cyr + lat
    if total == 0:
        return ""
    if cyr / total >= 0.6:
        return "ru"
    if lat / total >= 0.6:
        return "en"
    return "mixed"
