"""Keyword-based job-query intent classifier."""

from __future__ import annotations

from typing import Protocol


class Classifier(Protocol):
    """Protocol for query-intent classifiers."""

    def classify(self, text: str) -> str:
        """Return an intent label (e.g. ``\"Position\"``, ``\"Technology\"``)."""


class IntentClassifier:
    """Simple rule-based classifier that returns one of four intents.

    Intent is determined by scanning the query for keyword groups in order
    of precedence:

    - ``Position`` – words like *job*, *role*, *senior*, *remote*.
    - ``Technology`` – tech stack tokens such as *python*, *react*, *aws*.
    - ``Company`` – terms like *at*, *startup*, *corp*.
    - ``General`` – fallback when nothing else matches.
    """

    _POSITION_WORDS: list[str] = [
        "job", "position", "role", "vacancy", "opening", "hiring",
        "work", "remote", "senior", "junior", "lead", "manager",
    ]
    _TECH_WORDS: list[str] = [
        "python", "javascript", "react", "node", "golang", "rust", "java",
        "aws", "docker", "kubernetes", "devops", "backend", "frontend",
        "full.stack", "engineer", "developer", "sre", "data",
    ]
    _COMPANY_WORDS: list[str] = [
        "at ", "company", "startup", "corp", "inc", "ltd", "gmbh",
    ]

    def classify(self, query: str) -> str:
        """Classify *query* into one of the four intent categories.

        Args:
            query: Free-text job search query.

        Returns:
            ``\"Position\"``, ``\"Technology\"``, ``\"Company\"``, or
            ``\"General\"``.
        """
        q = query.lower()
        if any(kw in q for kw in self._POSITION_WORDS):
            return "Position"
        if any(kw in q for kw in self._TECH_WORDS):
            return "Technology"
        if any(kw in q for kw in self._COMPANY_WORDS):
            return "Company"
        return "General"
