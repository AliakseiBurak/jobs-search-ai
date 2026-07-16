"""Company lookup via DuckDuckGo search."""

from __future__ import annotations

import re
from typing import Any

from ..searchers.duckduckgo_searcher import DuckDuckGoSearcher

_LOCATION_PATTERN: re.Pattern = re.compile(
    r"(?:based in|located in|headquarters?\s*(?:in|:)?)"
    r"\s*([A-Z][A-Za-z\s]+(?:,\s*[A-Z]{2})?)",
    re.IGNORECASE,
)


class CompanyEnricher:
    """Looks up a company's description, location and careers page via web search.

    Relies on a :class:`DuckDuckGoSearcher` for the underlying search.
    """

    def __init__(self, searcher: DuckDuckGoSearcher) -> None:
        """Initialise enricher.

        Args:
            searcher: A :class:`DuckDuckGoSearcher` instance to run queries.
        """
        self._searcher: DuckDuckGoSearcher = searcher

    async def enrich(self, name: str) -> dict[str, Any]:
        """Search for *name* and extract metadata.

        Args:
            name: Company name to look up.

        Returns:
            A dict with keys ``name``, ``description``, ``location``,
            ``careers_url``.
        """
        q = f"{name} company about careers"
        results = await self._searcher.search(q, max_results=8)

        description = ""
        careers_url = ""
        location = ""

        for r in results:
            snippet = r.get("body", "")
            href = r.get("href", "")
            if not description and len(snippet) > 30:
                description = snippet[:500]
            if not careers_url and "career" in href.lower():
                careers_url = href
            if not location:
                loc_m = _LOCATION_PATTERN.search(snippet)
                if loc_m:
                    location = loc_m.group(1).strip()[:100]

        return {
            "name": name,
            "description": description,
            "location": location,
            "careers_url": careers_url,
        }
