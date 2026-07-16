"""Stateless helper that extracts structured fields from raw page text."""

from __future__ import annotations

import re


class TextExtractor:
    """Collection of static extraction methods for common job-page fields.

    Each method uses regex heuristics and may return empty strings when
    nothing is found.
    """

    _SALARY_PATTERNS: list[str] = [
        r"(?i)(\$|€|£|USD|EUR|GBP)\s*[\d,]+(?:k|K|,\d{3})?"
        r"(?:\s*[-–to]+\s*\$?(?:[\d,]+(?:k|K)?)?)\s*(?:/|per)"
        r"\s*(?:year|yr|annum|month|mo|hour|hr)",
        r"(?i)(?:salary|pay|compensation)[:\s]*[\$€£][\d,]+(?:k|K)?"
        r"(?:\s*[-–to]+\s*[\$€£]?[\d,]+(?:k|K)?)?"
        r"(?:\s*(?:/|per)\s*(?:year|yr|annum|month|hour|hr))?",
        r"(?i)[\$€£][\d,]+(?:k|K)?\s*[-–to]+\s*[\$€£]?[\d,]+(?:k|K)?",
    ]

    _EMAIL_PATTERN: str = r"[\w.+-]+@[\w-]+\.[\w.-]+"

    _CONTACT_KEYWORDS: list[str] = [
        "recruiter", "contact", "apply to", "email", "hr@", "hiring",
    ]

    _REQUIREMENT_TRIGGERS: list[str] = [
        "requirement", "qualification", "you have", "what we look",
    ]
    _REQUIREMENT_STOPS: list[str] = [
        "responsibility", "benefit", "about us", "how to apply",
    ]

    @staticmethod
    def extract_salary(text: str) -> str:
        """Try to locate a salary range in *text* via regex."""
        for pat in TextExtractor._SALARY_PATTERNS:
            m = re.search(pat, text)
            if m:
                return m.group(0)[:120]
        return ""

    @staticmethod
    def extract_email(text: str) -> str:
        """Extract the first email address found in *text*."""
        m = re.search(TextExtractor._EMAIL_PATTERN, text)
        return m.group(0) if m else ""

    @classmethod
    def extract_contact_info(cls, text: str, email: str = "") -> str:
        """Gather context lines around contact-related keywords."""
        lines = text.split("\n")
        contact_lines: list[str] = []
        for i, ln in enumerate(lines):
            if any(kw in ln.lower() for kw in cls._CONTACT_KEYWORDS):
                start = max(0, i - 1)
                end = min(len(lines), i + 3)
                chunk = "\n".join(lines[start:end])
                if chunk not in contact_lines:
                    contact_lines.append(chunk)
        combined = "; ".join(contact_lines[:3])
        if email and email not in combined:
            combined = f"{combined}; {email}" if combined else email
        return combined[:300]

    @classmethod
    def extract_requirements(cls, text: str) -> str:
        """Heuristic extraction of requirements/qualifications from page text."""
        lines = text.split("\n")
        req_lines: list[str] = []
        capture = False
        for ln in lines:
            lower = ln.lower().strip()
            if any(kw in lower for kw in cls._REQUIREMENT_TRIGGERS):
                capture = True
            if capture:
                if any(kw in lower for kw in cls._REQUIREMENT_STOPS):
                    capture = False
                    continue
                if len(ln) > 10:
                    req_lines.append(ln.strip())
        return "\n".join(req_lines[:15]) if req_lines else ""
