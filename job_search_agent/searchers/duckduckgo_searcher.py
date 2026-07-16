"""Searcher implementation backed by the DuckDuckGo Search API."""

from __future__ import annotations

import asyncio
from typing import Any

from ddgs import DDGS

from ..config import DDG_MAX_RETRIES


class DuckDuckGoSearcher:
    """Wraps the DuckDuckGo instant-answer API with retry logic.

    Uses ``asyncio.get_running_loop().run_in_executor`` to offload the
    synchronous DDGS call to a thread-pool, keeping the async event loop
    responsive.
    """

    def __init__(self, retries: int = DDG_MAX_RETRIES) -> None:
        """Initialise searcher.

        Args:
            retries: Number of times to retry a failed search.
        """
        self._retries: int = retries

    async def search(self, query: str, max_results: int = 10) -> list[dict[str, Any]]:
        """Execute a DuckDuckGo text search.

        Args:
            query:       The search query string.
            max_results: Maximum number of results to return.

        Returns:
            A list of result dicts with keys ``title``, ``href``, ``body``.
            Empty list on repeated failure.
        """
        for attempt in range(self._retries):
            try:
                loop = asyncio.get_running_loop()

                def _sync() -> list[dict[str, Any]]:
                    with DDGS() as ddgs:
                        return list(ddgs.text(query, max_results=max_results))

                return await loop.run_in_executor(None, _sync)
            except Exception as exc:
                if attempt < self._retries - 1:
                    await asyncio.sleep(1)
                else:
                    print(f"[DDG] search failed for '{query[:60]}': {exc}")
        return []
