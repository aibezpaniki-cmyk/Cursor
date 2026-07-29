"""FirecrawlParser — official Firecrawl scrape API."""

from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

import requests

from tap.parsers.base_parser import BaseParser, ParsedArticle, ParserError


class FirecrawlParser(BaseParser):
    """
    Scrape a URL via Firecrawl ``POST /v1/scrape`` (also tries ``/v2/scrape``).

    Docs: https://docs.firecrawl.dev/features/scrape
    """

    name = "firecrawl"
    DEFAULT_BASE = "https://api.firecrawl.dev"

    def is_ready(self) -> bool:
        return self.enabled and bool(self.api_key)

    def parse(self, url: str) -> ParsedArticle:
        if not self.is_ready():
            raise ParserError("FirecrawlParser is disabled or missing api_key")
        target = (url or "").strip()
        if not target:
            raise ParserError("FirecrawlParser: empty url")

        base = (self.base_url or self.DEFAULT_BASE).rstrip("/")
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "url": target,
            "formats": ["markdown", "html"],
        }

        last_error = ""
        for path in ("/v1/scrape", "/v2/scrape"):
            endpoint = f"{base}{path}"
            try:
                response = requests.post(
                    endpoint,
                    headers=headers,
                    json=payload,
                    timeout=self.timeout,
                )
            except requests.RequestException as exc:
                last_error = str(exc)
                self.logger.warning(
                    "FirecrawlParser: request failed %s (%s)",
                    endpoint,
                    exc,
                )
                continue

            if response.status_code >= 400:
                last_error = f"HTTP {response.status_code}: {response.text[:300]}"
                self.logger.warning(
                    "FirecrawlParser: %s → %s",
                    endpoint,
                    last_error,
                )
                continue

            try:
                body = response.json()
            except ValueError as exc:
                last_error = f"invalid JSON: {exc}"
                continue

            article = self._to_article(target, body)
            if article.content.strip() or article.title.strip():
                return article
            last_error = "empty content in Firecrawl response"

        raise ParserError(f"FirecrawlParser failed: {last_error or 'unknown error'}")

    def _to_article(self, url: str, body: dict[str, Any]) -> ParsedArticle:
        data = body.get("data") if isinstance(body.get("data"), dict) else body
        if not isinstance(data, dict):
            data = {}

        metadata = data.get("metadata") if isinstance(data.get("metadata"), dict) else {}
        title = str(
            metadata.get("title")
            or data.get("title")
            or ""
        ).strip()
        content = str(
            data.get("markdown")
            or data.get("content")
            or data.get("html")
            or ""
        ).strip()
        author = str(
            metadata.get("author")
            or metadata.get("og:author")
            or ""
        ).strip()
        published_at = str(
            metadata.get("publishedTime")
            or metadata.get("published_at")
            or metadata.get("article:published_time")
            or ""
        ).strip()
        language = str(
            metadata.get("language")
            or metadata.get("lang")
            or ""
        ).strip()
        source_url = str(
            metadata.get("sourceURL")
            or metadata.get("url")
            or url
        ).strip() or url

        images: list[str] = []
        for key in ("ogImage", "og:image", "image"):
            value = metadata.get(key)
            if isinstance(value, str) and value.strip():
                images.append(value.strip())
            elif isinstance(value, list):
                images.extend(str(item).strip() for item in value if str(item).strip())
        raw_images = data.get("images")
        if isinstance(raw_images, list):
            images.extend(str(item).strip() for item in raw_images if str(item).strip())

        # de-dupe preserve order
        seen: set[str] = set()
        unique_images: list[str] = []
        for image in images:
            if image not in seen:
                seen.add(image)
                unique_images.append(image)

        if not language:
            language = _guess_language(f"{title} {content}")

        meta_out = {
            "parser": self.name,
            "firecrawl": {
                "status": body.get("success"),
                "source": urlparse(source_url).netloc,
            },
            "raw_metadata": {
                key: metadata[key]
                for key in (
                    "description",
                    "keywords",
                    "statusCode",
                    "ogDescription",
                )
                if key in metadata
            },
        }
        return ParsedArticle(
            title=title,
            content=content,
            author=author,
            published_at=published_at,
            language=language,
            url=source_url,
            images=unique_images,
            metadata=meta_out,
        )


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
