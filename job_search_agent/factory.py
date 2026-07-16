"""Dependency-injection container — single place that wires the object graph."""

from __future__ import annotations

from .agent.job_search_agent import JobSearchAgent
from .agent.report_builder import ReportBuilder
from .classifiers.intent_classifier import IntentClassifier
from .enrichers.company_enricher import CompanyEnricher
from .extractors.text_extractor import TextExtractor
from .orchestrator.search_orchestrator import SearchOrchestrator
from .parsers.site_list_parser import SiteListParser
from .scrapers.vacancy_scraper import VacancyScraper
from .searchers.duckduckgo_searcher import DuckDuckGoSearcher
from .searchers.site_searcher import SiteSearcher
from .ui.gradio_app import GradioApp


def create_app(
    list_md_path: str = "list.md",
) -> GradioApp:
    """Build and wire the fully-configured application.

    Args:
        list_md_path: Path to the site-list file (default ``list.md``).

    Returns:
        A ready-to-launch :class:`GradioApp` instance with all
        dependencies injected.
    """
    # --- leaf services (no dependencies) ---
    extractor = TextExtractor()
    parser = SiteListParser(list_md_path)
    searcher = DuckDuckGoSearcher()
    classifier = IntentClassifier()

    # --- services that depend on leaf services ---
    site_searcher = SiteSearcher(searcher)
    scraper = VacancyScraper(extractor)
    enricher = CompanyEnricher(searcher)
    report_builder = ReportBuilder(extractor)

    # --- pipeline ---
    orchestrator = SearchOrchestrator(
        searcher=searcher,
        site_searcher=site_searcher,
        scraper=scraper,
        classifier=classifier,
        enricher=enricher,
        report_builder=report_builder,
    )

    # --- optional LLM agent ---
    agent = JobSearchAgent(
        searcher=searcher,
        site_searcher=site_searcher,
        scraper=scraper,
        enricher=enricher,
    )

    # --- UI ---
    app = GradioApp(
        orchestrator=orchestrator,
        agent=agent,
        parser=parser,
    )
    return app
