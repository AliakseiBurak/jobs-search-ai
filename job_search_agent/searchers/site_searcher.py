"""Scoped site search using site:domain queries."""

from __future__ import annotations

import asyncio
from typing import Any, Protocol
from urllib.parse import urlparse


class Searcher(Protocol):
    """Protocol for any web-search provider."""

    async def search(self, query: str, max_results: int = 10) -> list[dict[str, Any]]:
        """Execute a text search and return results."""


class SiteSearcher:
    """Runs parallel site‑scoped searches via a :class:`Searcher`.

    For each site URL provided it builds a ``site:domain <query>`` filter
    and dispatches the searches concurrently with ``asyncio.gather``.
    """

    def __init__(self, searcher: Searcher) -> None:
        """Initialise with a :class:`Searcher` implementation.

        Args:
            searcher: Any object conforming to the ``Searcher`` protocol.
        """
        self._searcher: Searcher = searcher

    async def search_sites(self, sites: list[str], query: str) -> list[dict[str, Any]]:
        """Search each site in *sites* with a ``site:domain`` filter.

        Args:
            sites: List of fully-qualified site URLs.
            query: The user's job search query.

        Returns:
            Flattened list of results across all sites.
        """
        tasks = [self._search_single_site(s, query) for s in sites]
        all_results = await asyncio.gather(*tasks, return_exceptions=True)
        flat: list[dict[str, Any]] = []
        for res in all_results:
            if isinstance(res, Exception):
                print(f"[site search] error: {res}")
                continue
            flat.extend(res)
        return flat

    async def _search_single_site(self, site_url: str, query: str) -> list[dict[str, Any]]:
        """Run one site‑scoped search and tag results with the source site."""
        domain = urlparse(site_url).netloc.replace("www.", "")
        site_q = f"site:{domain} {query}"
        results = await self._searcher.search(site_q, max_results=10)
        for r in results:
            r["source_site"] = site_url
        return results
