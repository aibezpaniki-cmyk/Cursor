"""Multi-parser layer for article extraction."""

from __future__ import annotations

from taipu.parsers.base_parser import BaseParser, ParsedArticle, ParserError
from taipu.parsers.cache import ParserCache
from taipu.parsers.firecrawl_parser import FirecrawlParser
from taipu.parsers.html_parser import HtmlParser
from taipu.parsers.parser_manager import ParserManager
from taipu.parsers.research_manager import ResearchManager
from taipu.parsers.scrapecreators_parser import ScrapeCreatorsParser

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
