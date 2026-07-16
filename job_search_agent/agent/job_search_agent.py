"""Pydantic AI Agent wrapper with tool registration."""

from __future__ import annotations

import asyncio
import os
import textwrap
from typing import Any

from pydantic_ai import Agent, RunContext

from ..config import DEFAULT_MODEL, SCRAPE_DELAY, has_api_key
from ..models.job_search_report import JobSearchReport
from ..models.search_state import SearchState
from ..searchers.duckduckgo_searcher import DuckDuckGoSearcher
from ..searchers.site_searcher import SiteSearcher
from ..scrapers.vacancy_scraper import VacancyScraper
from ..enrichers.company_enricher import CompanyEnricher

_SYSTEM_PROMPT = textwrap.dedent("""\
You are a Deep Job Search Agent. Your task is to help the user find great job
opportunities matching their free-text query.

AVAILABLE TOOLS
---------------
1. search_duckduckgo(query, max_results) — general web search via DDG.
2. search_job_boards(query, sites) — search specific job-board domains in
   parallel using site:domain queries.
3. scrape_vacancy_page(url) — fetch and extract structured content from a
   single job vacancy URL.
4. enrich_company(company_name) — find company description, location and
   careers page via DDG.

WORKFLOW
--------
STEP 1 — Understand the query. Call search_duckduckgo to get a feel for the
         job landscape related to the user's request. Classify the intent as
         Position, Technology, Company, or General.

STEP 2 — Search job boards. Call search_job_boards with the user's query and
         the list of available sites (passed in the prompt or context).
         Collect all returned vacancy URLs.

STEP 3 — For each UNIQUE company mentioned in the results, call
         enrich_company to gather background info.

STEP 4 — For the top 3-5 most promising vacancy URLs, call
         scrape_vacancy_page to extract full details (title, responsibilities,
         requirements, salary, recruiter contact).

STEP 5 — Synthesise everything into a JobSearchReport with an executive
         summary, company profiles, vacancy details, any risks/conflicts, and
         a list of best-matching vacancy URLs.

RULES
-----
- Always respect ctx.deps.visited_urls — never scrape the same URL twice.
- If a tool call fails, log the error and continue without crashing.
- Use parallel execution where possible (tools already parallelize internally).
- Rate-limit with short delays between individual page scrapes.
""")


class JobSearchAgent:
    """Wraps a :class:`pydantic_ai.Agent` with dependency-injected tools.

    The four tools (DDG search, site search, page scraping, company
    enrichment) are wired to the corresponding service instances at
    construction time via ``@agent.tool`` closures.

    Usage::

        agent = JobSearchAgent(searcher, site_searcher, scraper, enricher)
        report = await agent.run(query, deps=SearchState())
    """

    def __init__(
        self,
        searcher: DuckDuckGoSearcher,
        site_searcher: SiteSearcher,
        scraper: VacancyScraper,
        enricher: CompanyEnricher,
    ) -> None:
        """Initialise agent and register tools on the internal Pydantic AI Agent.

        Args:
            searcher:      For general DDG searches.
            site_searcher: For site-scoped searches.
            scraper:       For scraping individual vacancy pages.
            enricher:      For looking up company information.
        """
        self._searcher: DuckDuckGoSearcher = searcher
        self._site_searcher: SiteSearcher = site_searcher
        self._scraper: VacancyScraper = scraper
        self._enricher: CompanyEnricher = enricher

        self._agent: Agent[SearchState, JobSearchReport] = self._build_agent()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def run(self, query: str, deps: SearchState) -> JobSearchReport:
        """Execute the agent with *query* and return a structured report.

        Args:
            query: Free-text job search query.
            deps:  Runtime state (visited URLs, intermediate data).

        Returns:
            A fully populated :class:`JobSearchReport`.
        """
        result = await self._agent.run(query, deps=deps)
        return result.data

    @property
    def available(self) -> bool:
        """``True`` when an LLM API key is configured in the environment."""
        return has_api_key()

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _build_agent(self) -> Agent[SearchState, JobSearchReport]:
        agent: Agent[SearchState, JobSearchReport] = Agent(
            os.environ.get("LLM_MODEL", DEFAULT_MODEL),
            deps_type=SearchState,
            output_type=JobSearchReport,
            system_prompt=_SYSTEM_PROMPT,
            model_settings={"temperature": 0.1, "max_tokens": 8192},
            retries=2,
            defer_model_check=True,
        )

        searcher = self._searcher
        site_searcher = self._site_searcher
        scraper = self._scraper
        enricher = self._enricher

        @agent.tool
        async def search_duckduckgo(
            ctx: RunContext[SearchState],
            query: str,
            max_results: int = 10,
        ) -> list[dict[str, Any]]:
            """Search DuckDuckGo for the given query."""
            return await searcher.search(query, max_results)

        @agent.tool
        async def search_job_boards(
            ctx: RunContext[SearchState],
            query: str,
            sites: list[str],
        ) -> list[dict[str, Any]]:
            """Search multiple job boards in parallel."""
            return await site_searcher.search_sites(sites, query)

        @agent.tool
        async def scrape_vacancy_page(
            ctx: RunContext[SearchState],
            url: str,
        ) -> dict[str, Any]:
            """Fetch and extract content from a single job vacancy URL."""
            if url in ctx.deps.visited_urls:
                return {"url": url, "cached": True}
            ctx.deps.visited_urls.append(url)
            await asyncio.sleep(SCRAPE_DELAY)
            return await scraper.scrape(url)

        @agent.tool
        async def enrich_company(
            ctx: RunContext[SearchState],
            company_name: str,
        ) -> dict[str, Any]:
            """Search for information about a company."""
            return await enricher.enrich(company_name)

        return agent
