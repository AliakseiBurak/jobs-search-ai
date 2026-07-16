"""Mutable state object threaded through the Pydantic AI agent's RunContext."""

from typing import Any

from pydantic import BaseModel, Field


class SearchState(BaseModel):
    """Holds runtime state for a single job-search session.

    Tracks already-visited URLs (to avoid duplicate scrapes) and stores
    intermediate results collected by agent tools.
    """

    visited_urls: list[str] = Field(default_factory=list)
    selected_sites: list[str] = Field(default_factory=list)
    intermediate_results: dict[str, Any] = Field(default_factory=dict)

    model_config = dict(arbitrary_types_allowed=True)
