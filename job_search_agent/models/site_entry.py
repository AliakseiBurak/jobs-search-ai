"""Value object representing a single job board or company site entry."""

from dataclasses import dataclass


@dataclass
class SiteEntry:
    """A named URL entry parsed from the list.md file.

    Attributes:
        name: Human-readable label (e.g. \"We Work Remotely\").
        url:  Fully-qualified URL (e.g. \"https://weworkremotely.com\").
    """

    name: str
    url: str
