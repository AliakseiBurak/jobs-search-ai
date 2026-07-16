"""DTO representing a single job vacancy scraped from a job board."""

from pydantic import BaseModel


class Vacancy(BaseModel):
    """Structured data extracted from a job-vacancy web page.

    Attributes:
        title:             Job title.
        company:           Hiring company name.
        url:               Link to the original vacancy page.
        responsibilities:  Key responsibilities / day-to-day tasks.
        requirements:      Required skills, experience, qualifications.
        salary:            Salary range, if found.
        recruiter_contact: Contact information for the recruiter.
    """

    title: str = ""
    company: str = ""
    url: str = ""
    responsibilities: str = ""
    requirements: str = ""
    salary: str = ""
    recruiter_contact: str = ""
