"""Multi-parser layer for article extraction."""

from __future__ import annotations

from tap.parsers.base_parser import BaseParser, ParsedArticle, ParserError
from tap.parsers.cache import ParserCache
from tap.parsers.firecrawl_parser import FirecrawlParser
from tap.parsers.html_parser import HtmlParser
from tap.parsers.parser_manager import ParserManager
from tap.parsers.research_manager import ResearchManager
from tap.parsers.scrapecreators_parser import ScrapeCreatorsParser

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
