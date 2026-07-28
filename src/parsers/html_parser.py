"""HtmlParser — requests + BeautifulSoup + readability-lxml."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from parsers.base_parser import BaseParser, ParsedArticle, ParserError

try:
    from readability import Document
except ImportError:  # pragma: no cover - dependency declared in requirements
    Document = None  # type: ignore[misc, assignment]


_WS_RE = re.compile(r"\s+")


class HtmlParser(BaseParser):
    """
    Download a page with ``requests``, extract the main article with
    readability-lxml, and enrich metadata via BeautifulSoup.
    """

    name = "html"
    DEFAULT_HEADERS = {
        "User-Agent": (
            "Mozilla/5.0 (compatible; telegram-ai-publisher/0.1; "
            "+https://github.com/aibezpaniki-cmyk/Cursor)"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "ru,en;q=0.8",
    }

    def is_ready(self) -> bool:
        return self.enabled

    def parse(self, url: str) -> ParsedArticle:
        if not self.is_ready():
            raise ParserError("HtmlParser is disabled")
        target = (url or "").strip()
        if not target:
            raise ParserError("HtmlParser: empty url")
        if Document is None:
            raise ParserError("HtmlParser: readability-lxml is not installed")

        try:
            response = requests.get(
                target,
                headers=self.DEFAULT_HEADERS,
                timeout=self.timeout,
                allow_redirects=True,
            )
        except requests.RequestException as exc:
            raise ParserError(f"HtmlParser request failed: {exc}") from exc

        if response.status_code >= 400:
            raise ParserError(
                f"HtmlParser HTTP {response.status_code} for {target}"
            )

        html = response.text or ""
        if not html.strip():
            raise ParserError("HtmlParser: empty HTML body")

        final_url = str(response.url or target)
        soup = BeautifulSoup(html, "lxml")
        title = _meta_content(soup, ("og:title", "twitter:title")) or _clean(
            soup.title.string if soup.title else ""
        )
        author = (
            _meta_content(soup, ("author", "article:author", "og:article:author"))
            or _rel_author(soup)
        )
        published_at = _meta_content(
            soup,
            (
                "article:published_time",
                "og:published_time",
                "pubdate",
                "date",
                "DC.date.issued",
            ),
        )
        language = (
            (soup.html.get("lang") if soup.html else None)
            or _meta_content(soup, ("og:locale", "language", "content-language"))
            or ""
        )
        language = str(language or "").strip().replace("_", "-")[:16]

        try:
            document = Document(html)
            summary_html = document.summary(html_partial=True) or ""
            readable_title = _clean(document.title() or "")
            if readable_title and (
                not title or len(readable_title) > len(title)
            ):
                title = readable_title
            content_soup = BeautifulSoup(summary_html, "lxml")
            content = _clean(content_soup.get_text("\n", strip=True))
        except Exception as exc:  # noqa: BLE001
            self.logger.warning("HtmlParser: readability failed (%s)", exc)
            content = _clean(soup.get_text("\n", strip=True))

        if not content:
            raise ParserError("HtmlParser: could not extract article content")

        images = _extract_images(soup, final_url)
        if not language:
            language = _guess_language(f"{title} {content}")

        description = _meta_content(
            soup, ("description", "og:description", "twitter:description")
        )
        return ParsedArticle(
            title=title,
            content=content,
            author=author,
            published_at=published_at,
            language=language,
            url=final_url,
            images=images,
            metadata={
                "parser": self.name,
                "description": description,
                "status_code": response.status_code,
                "content_type": response.headers.get("Content-Type", ""),
            },
        )


def _clean(value: Any) -> str:
    return _WS_RE.sub(" ", str(value or "")).strip()


def _meta_content(soup: BeautifulSoup, names: tuple[str, ...]) -> str:
    for name in names:
        tag = soup.find("meta", attrs={"property": name}) or soup.find(
            "meta", attrs={"name": name}
        )
        if tag and tag.get("content"):
            return _clean(tag.get("content"))
    return ""


def _rel_author(soup: BeautifulSoup) -> str:
    tag = soup.find("a", attrs={"rel": "author"})
    if tag:
        return _clean(tag.get_text(" ", strip=True))
    return ""


def _extract_images(soup: BeautifulSoup, base_url: str) -> list[str]:
    images: list[str] = []
    og = soup.find("meta", attrs={"property": "og:image"})
    if og and og.get("content"):
        images.append(urljoin(base_url, str(og.get("content")).strip()))
    for img in soup.find_all("img", src=True):
        src = str(img.get("src") or "").strip()
        if not src or src.startswith("data:"):
            continue
        absolute = urljoin(base_url, src)
        if absolute not in images:
            images.append(absolute)
        if len(images) >= 12:
            break
    return images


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
