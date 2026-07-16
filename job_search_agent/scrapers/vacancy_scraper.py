"""Fetch and extract structured content from a job-vacancy web page."""

from __future__ import annotations

from typing import Any

from bs4 import BeautifulSoup
from httpx import AsyncClient, HTTPError, TimeoutException

from ..config import HTTP_TIMEOUT, SCRAPE_DELAY
from ..extractors.text_extractor import TextExtractor

_HEADERS: dict[str, str] = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/125.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml",
}


class VacancyScraper:
    """Fetches a URL, parses the HTML and extracts job details.

    Uses ``httpx.AsyncClient`` for HTTP and ``BeautifulSoup`` (lxml) for
    parsing.  Delegates field-level extraction to a :class:`TextExtractor`.
    """

    def __init__(self, extractor: TextExtractor, delay: float = SCRAPE_DELAY) -> None:
        """Initialise scraper.

        Args:
            extractor: A :class:`TextExtractor` for salary/contact extraction.
            delay:     Minimum seconds to wait between scrapes (rate limiting).
        """
        self._extractor: TextExtractor = extractor
        self._delay: float = delay

    @property
    def delay(self) -> float:
        """Rate‑limiting delay applied **after** each scrape."""
        return self._delay

    async def scrape(self, url: str) -> dict[str, Any]:
        """Fetch *url* and return extracted fields.

        Returns a dict with keys ``url``, ``title``, ``text``, ``salary``,
        ``recruiter_contact``.  On HTTP/network failure includes an ``error``
        key.
        """
        try:
            async with AsyncClient(timeout=HTTP_TIMEOUT, follow_redirects=True) as client:
                resp = await client.get(url, headers=_HEADERS)
                resp.raise_for_status()
        except (HTTPError, TimeoutException, OSError) as exc:
            return {"url": url, "error": str(exc)[:200]}

        soup = BeautifulSoup(resp.text, "lxml")

        title = ""
        h1 = soup.find("h1")
        if h1:
            title = h1.get_text(strip=True)
        if not title and soup.title:
            title = soup.title.get_text(strip=True)

        body = soup.find("body")
        text = body.get_text(separator="\n", strip=True) if body else ""
        lines = [ln for ln in text.split("\n") if len(ln) > 15]
        full_text = "\n".join(lines[:300])

        salary = self._extractor.extract_salary(full_text)
        email = self._extractor.extract_email(full_text)
        contact = self._extractor.extract_contact_info(full_text, email)

        return {
            "url": url,
            "title": title[:300],
            "text": full_text[:5000],
            "salary": salary,
            "recruiter_contact": contact,
        }
