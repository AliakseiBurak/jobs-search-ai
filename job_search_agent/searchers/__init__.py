"""Web-search abstraction and DuckDuckGo-based implementations."""

from .duckduckgo_searcher import DuckDuckGoSearcher
from .site_searcher import SiteSearcher

__all__ = ["DuckDuckGoSearcher", "SiteSearcher"]
