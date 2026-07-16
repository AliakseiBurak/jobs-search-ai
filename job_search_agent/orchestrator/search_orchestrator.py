"""Deterministic job-search pipeline that drives all services."""

from __future__ import annotations

import asyncio
import re
from typing import Any, Protocol
from urllib.parse import urlparse

from ..config import SCRAPE_DELAY, TOP_VACANCIES, DDG_MAX_RESULTS, MAX_COMPANIES
from ..models.job_search_report import JobSearchReport
from ..searchers.duckduckgo_searcher import DuckDuckGoSearcher
from ..searchers.site_searcher import SiteSearcher
from ..scrapers.vacancy_scraper import VacancyScraper
from ..classifiers.intent_classifier import IntentClassifier
from ..enrichers.company_enricher import CompanyEnricher
from ..agent.report_builder import ReportBuilder


class Pipeline(Protocol):
    """Protocol for job-search pipelines."""

    async def execute(self, query: str, sites: list[str]) -> JobSearchReport:
        """Run a full search and return a structured report."""


class SearchOrchestrator:
    """Coordinates the multi-stage job-search workflow.

    Stages:
    1. Intent classification.
    2. General DDG search for landscape.
    3. Parallel site‑scoped searches.
    4. Company-name extraction and parallel enrichment.
    5. Vacancy-URL ranking and scraping (with rate limiting).
    6. Report assembly via :class:`ReportBuilder`.
    """

    def __init__(
        self,
        searcher: DuckDuckGoSearcher,
        site_searcher: SiteSearcher,
        scraper: VacancyScraper,
        classifier: IntentClassifier,
        enricher: CompanyEnricher,
        report_builder: ReportBuilder,
    ) -> None:
        """Wire all dependencies.

        Args:
            searcher:      General DDG search.
            site_searcher: Site‑scoped searches.
            scraper:       Vacancy-page scraper.
            classifier:    Query intent classifier.
            enricher:      Company information lookup.
            report_builder: Final report assembler.
        """
        self._searcher: DuckDuckGoSearcher = searcher
        self._site_searcher: SiteSearcher = site_searcher
        self._scraper: VacancyScraper = scraper
        self._classifier: IntentClassifier = classifier
        self._enricher: CompanyEnricher = enricher
        self._report_builder: ReportBuilder = report_builder

    async def execute(self, query: str, sites: list[str]) -> JobSearchReport:
        """Run the full pipeline end‑to‑end.

        Args:
            query: Free-text job search query.
            sites: List of job-board URLs to search.

        Returns:
            A :class:`JobSearchReport` with all collected data.
        """
        # Stage 1 — classify intent
        intent = self._classifier.classify(query)

        # Stage 2 — general DDG landscape search
        ddg_results = await self._searcher.search(query, max_results=DDG_MAX_RESULTS)

        # Stage 3 — parallel site‑specific searches
        site_results = await self._site_searcher.search_sites(sites, query)
        all_results = ddg_results + site_results

        # Stage 4 — company extraction & enrichment
        company_names = self._extract_company_names(all_results)
        company_tasks = [self._enricher.enrich(name) for name in company_names]
        company_results = await asyncio.gather(*company_tasks, return_exceptions=True)
        valid_companies: list[dict[str, Any]] = []
        for cr in company_results:
            if isinstance(cr, Exception):
                print(f"[enrich] error: {cr}")
                continue
            valid_companies.append(cr)

        # Stage 5 — collect vacancy URLs & scrape top N
        vacancy_urls = self._collect_vacancy_urls(all_results)
        top_urls = vacancy_urls[:TOP_VACANCIES]

        scraped: list[dict[str, Any]] = []
        for url in top_urls:
            result = await self._scraper.scrape(url)
            scraped.append(result)
            await asyncio.sleep(self._scraper.delay)

        # Stage 6 — assemble report
        return await self._report_builder.build(
            query=query,
            intent=intent,
            raw_results=all_results,
            companies=valid_companies,
            scraped=scraped,
        )

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _extract_company_names(
        results: list[dict[str, Any]],
    ) -> list[str]:
        """Heuristic extraction of candidate company names from result snippets."""
        _STOP_WORDS = frozenset(
            {"the", "this", "what", "your", "our", "when", "that", "with"}
        )
        _NAME_PATTERN = re.compile(r"([A-Z][a-z]+(?:\s[A-Z][a-z]+){0,3})")

        names: list[str] = []
        for r in results:
            snippet = f"{r.get('body', '')} {r.get('title', '')}"
            for candidate in _NAME_PATTERN.findall(snippet):
                if (
                    len(candidate) > 2
                    and candidate.lower() not in _STOP_WORDS
                ):
                    names.append(candidate)
        return list(dict.fromkeys(names))[:MAX_COMPANIES]

    @staticmethod
    def _collect_vacancy_urls(
        results: list[dict[str, Any]],
    ) -> list[str]:
        """Extract unique ``http(s)`` URLs from search results."""
        seen: set[str] = set()
        urls: list[str] = []
        for r in results:
            href = r.get("href", "")
            if (
                href
                and urlparse(href).scheme in ("http", "https")
                and href not in seen
            ):
                seen.add(href)
                urls.append(href)
        return urls
