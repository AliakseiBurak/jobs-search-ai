"""Application-wide constants and environment-based configuration."""

import os

LIST_MD: str = "list.md"
DEFAULT_MODEL: str = os.environ.get("LLM_MODEL", "google:gemini-2.0-flash")
DDG_MAX_RETRIES: int = 2
SCRAPE_DELAY: float = 1.0
HTTP_TIMEOUT: int = 15
TOP_VACANCIES: int = 6
DDG_MAX_RESULTS: int = 10
MAX_COMPANIES: int = 12


def has_api_key() -> bool:
    """Return True if any recognised LLM API key is present in the environment."""
    return bool(
        os.environ.get("GOOGLE_API_KEY")
        or os.environ.get("GEMINI_API_KEY")
        or os.environ.get("OPENAI_API_KEY")
        or os.environ.get("ANTHROPIC_API_KEY")
    )
