"""Parser for the list.md site/company registry file."""

from __future__ import annotations

import re
from urllib.parse import urlparse

from ..config import LIST_MD
from ..models.site_entry import SiteEntry


_URL_PATTERN = re.compile(
    r"(https?://(?:[^\s/]+\.)+[^\s/]+(?:/[^\s]*)?"
    r"|(?:[^\s/]+\.)+(?:com|org|net|io|co|eu|nl|de|uk|app|dev|ai)(?:/[^\s]*)?)"
)


class SiteListParser:
    """Reads list.md and extracts named URL entries.

    Each line in list.md follows the approximate format::

        {index} {name} {url} {category} {description}

    This parser extracts the name and URL, normalises the URL, and
    deduplicates entries.
    """

    def __init__(self, path: str = LIST_MD) -> None:
        """Initialise parser with a path to the list file.

        Args:
            path: File path to the site-list markdown file.
        """
        self._path: str = path

    def parse(self) -> list[SiteEntry]:
        """Parse the file and return a list of :class:`SiteEntry` instances.

        Returns:
            A deduplicated list of site entries.
        """
        entries: list[SiteEntry] = []
        seen_urls: set[str] = set()

        with open(self._path) as f:
            for line in f:
                raw = line.strip()
                if not raw or raw.startswith("#"):
                    continue

                m = _URL_PATTERN.search(raw)
                if not m:
                    continue

                raw_url = m.group(1)
                url = raw_url.rstrip("/").split("#")[0]
                if not url.startswith("http"):
                    url = "https://" + url

                if url in seen_urls:
                    continue
                seen_urls.add(url)

                parts = raw.split()
                try:
                    url_idx = next(i for i, p in enumerate(parts) if raw_url in p)
                except StopIteration:
                    continue

                name_parts = parts[1:url_idx] if parts[0].isdigit() else parts[:url_idx]
                name = " ".join(name_parts).strip().rstrip(",")
                if not name or len(name) > 80:
                    name = urlparse(url).netloc.replace("www.", "")

                entries.append(SiteEntry(name=name, url=url))

        return entries
