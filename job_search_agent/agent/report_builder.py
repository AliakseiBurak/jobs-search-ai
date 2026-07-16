"""Compiles raw search/scrape results into a structured JobSearchReport."""

from __future__ import annotations

from typing import Any, Sequence

from ..extractors.text_extractor import TextExtractor
from ..models.company_profile import CompanyProfile
from ..models.job_search_report import JobSearchReport
from ..models.vacancy import Vacancy


class ReportBuilder:
    """Assembles a :class:`JobSearchReport` from intermediate data.

    Receives the user query, classified intent, raw DDG results,
    enriched company dicts, and scraped vacancy dicts, then
    deduplicates companies, builds :class:`Vacancy` / :class:`CompanyProfile`
    instances, and writes the executive summary.
    """

    def __init__(self, extractor: TextExtractor) -> None:
        """Initialise builder.

        Args:
            extractor: Used to extract requirements text from scraped pages.
        """
        self._extractor: TextExtractor = extractor

    async def build(
        self,
        query: str,
        intent: str,
        raw_results: list[dict[str, Any]],
        companies: list[dict[str, Any]],
        scraped: list[dict[str, Any]],
    ) -> JobSearchReport:
        """Construct a complete report.

        Args:
            query:       Original user query.
            intent:      Classified intent label.
            raw_results: Combined DDG + site-specific search results.
            companies:   List of enriched-company dicts.
            scraped:     List of scraped-vacancy dicts.

        Returns:
            A populated :class:`JobSearchReport`.
        """
        company_profiles = self._build_company_profiles(companies)
        vacancies = self._build_vacancies(scraped)
        scraped_urls = [s.get("url", "") for s in scraped if s.get("url")]

        summary = (
            f"**Query:** {query}\n\n"
            f"**Intent classified as:** {intent}\n\n"
            f"**Search completed.** Found {len(raw_results)} raw results across "
            f"the selected job boards. Identified {len(company_profiles)} unique "
            f"companies and scraped {len(scraped)} vacancy pages in depth."
        )

        return JobSearchReport(
            executive_summary=summary,
            company_profiles=company_profiles,
            vacancies=vacancies,
            risks_and_conflicts=[],
            best_matches=scraped_urls[:5],
        )

    def _build_company_profiles(
        self,
        companies: list[dict[str, Any]],
    ) -> list[CompanyProfile]:
        seen: set[str] = set()
        profiles: list[CompanyProfile] = []
        for c in companies:
            name = c.get("name", "").strip()
            if name and name.lower() not in seen:
                seen.add(name.lower())
                profiles.append(
                    CompanyProfile(
                        name=name,
                        description=c.get("description", ""),
                        location=c.get("location", ""),
                        careers_url=c.get("careers_url", ""),
                    )
                )
        return profiles

    def _build_vacancies(self, scraped: list[dict[str, Any]]) -> list[Vacancy]:
        vacancies: list[Vacancy] = []
        for s in scraped:
            vacancies.append(
                Vacancy(
                    title=s.get("title", ""),
                    url=s.get("url", ""),
                    salary=s.get("salary", ""),
                    recruiter_contact=s.get("recruiter_contact", ""),
                    requirements=self._extractor.extract_requirements(
                        s.get("text", "")
                    ),
                )
            )
        return vacancies
