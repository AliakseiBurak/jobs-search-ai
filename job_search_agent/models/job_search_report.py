"""Top-level output model returned by the job-search pipeline."""

from pydantic import BaseModel, Field

from .company_profile import CompanyProfile
from .vacancy import Vacancy


class JobSearchReport(BaseModel):
    """Complete report produced at the end of a search session.

    Attributes:
        executive_summary: High-level textual summary of results.
        company_profiles:  List of enriched company profiles.
        vacancies:         List of scraped vacancy details.
        risks_and_conflicts: Any warnings or conflicts detected.
        best_matches:      URLs of the best-matching vacancies.
    """

    executive_summary: str = ""
    company_profiles: list[CompanyProfile] = Field(default_factory=list)
    vacancies: list[Vacancy] = Field(default_factory=list)
    risks_and_conflicts: list[str] = Field(default_factory=list)
    best_matches: list[str] = Field(default_factory=list)
