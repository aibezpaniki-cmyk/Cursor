"""Multi-parser layer for article extraction."""

from __future__ import annotations

from parsers.base_parser import BaseParser, ParsedArticle, ParserError
from parsers.cache import ParserCache
from parsers.firecrawl_parser import FirecrawlParser
from parsers.html_parser import HtmlParser
from parsers.parser_manager import ParserManager
from parsers.research_manager import ResearchManager
from parsers.scrapecreators_parser import ScrapeCreatorsParser

__all__ = [
    "BaseParser",
    "FirecrawlParser",
    "HtmlParser",
    "ParsedArticle",
    "ParserCache",
    "ParserError",
    "ParserManager",
    "ResearchManager",
    "ScrapeCreatorsParser",
]
