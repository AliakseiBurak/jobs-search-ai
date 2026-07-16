"""DTO carrying enriched information about a company."""

from pydantic import BaseModel


class CompanyProfile(BaseModel):
    """Company metadata discovered during enrichment.

    Attributes:
        name:        Company name.
        description: Short textual description (from web search).
        location:    Headquarters location, if found.
        careers_url: Direct link to the company's careers/jobs page.
    """

    name: str = ""
    description: str = ""
    location: str = ""
    careers_url: str = ""
