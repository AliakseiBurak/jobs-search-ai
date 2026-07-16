"""Data-transfer objects (DTOs) used throughout the application."""

from .site_entry import SiteEntry
from .search_state import SearchState
from .company_profile import CompanyProfile
from .vacancy import Vacancy
from .job_search_report import JobSearchReport

__all__ = [
    "SiteEntry",
    "SearchState",
    "CompanyProfile",
    "Vacancy",
    "JobSearchReport",
]
