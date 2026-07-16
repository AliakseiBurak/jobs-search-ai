"""
Deep Job Search Agent
=====================
Pydantic AI agent + Gradio UI for intelligent job searching across
multiple boards with parallel scraping, company enrichment, and
structured reporting.

Setup:
  export GOOGLE_API_KEY="..."  (recommended, free tier)
  # or
  export OPENAI_API_KEY="..."
  export LLM_MODEL="openai:gpt-4o-mini"

Usage:
  python app.py
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import textwrap
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlparse

import gradio as gr
from bs4 import BeautifulSoup
from ddgs import DDGS
from httpx import AsyncClient, HTTPError, TimeoutException
from pydantic import BaseModel, Field

from pydantic_ai import Agent, RunContext

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

LIST_MD = "list.md"
DEFAULT_MODEL = "google:gemini-2.0-flash"
DDG_MAX_RETRIES = 2
SCRAPE_DELAY = 1.0
HTTP_TIMEOUT = 15

# ---------------------------------------------------------------------------
# list.md parser
# ---------------------------------------------------------------------------

SiteEntry = dict[str, str]


def parse_list_md(path: str = LIST_MD) -> list[SiteEntry]:
    """Parse list.md and return all site/company entries with name + url."""
    entries: list[SiteEntry] = []
    seen_urls: set[str] = set()

    url_re = re.compile(
        r"(https?://(?:[^\s/]+\.)+[^\s/]+(?:/[^\s]*)?|(?:[^\s/]+\.)+(?:com|org|net|io|co|eu|nl|de|uk|app|dev|ai)(?:/[^\s]*)?)"
    )

    with open(path) as f:
        for line in f:
            raw = line.strip()
            if not raw or raw.startswith("#"):
                continue

            m = url_re.search(raw)
            if not m:
                continue

            raw_url = m.group(1)
            url = raw_url.rstrip("/").split("#")[0]
            if not url.startswith("http"):
                url = "https://" + url

            if url in seen_urls:
                continue
            seen_urls.add(url)

            # Name sits between the leading number (or text) and the raw URL
            parts = raw.split()
            try:
                url_idx = next(i for i, p in enumerate(parts) if raw_url in p)
            except StopIteration:
                continue

            # Skip leading number if present
            name_parts = parts[1:url_idx] if parts[0].isdigit() else parts[:url_idx]
            name = " ".join(name_parts).strip().rstrip(",")
            if not name or len(name) > 80:
                name = urlparse(url).netloc.replace("www.", "")

            entries.append({"name": name, "url": url})

    return entries


# ---------------------------------------------------------------------------
# Pydantic models
# ---------------------------------------------------------------------------


class SearchState(BaseModel):
    visited_urls: list[str] = Field(default_factory=list)
    selected_sites: list[str] = Field(default_factory=list)
    intermediate_results: dict[str, Any] = Field(default_factory=dict)

    model_config = dict(arbitrary_types_allowed=True)


class CompanyProfile(BaseModel):
    name: str = ""
    description: str = ""
    location: str = ""
    careers_url: str = ""


class Vacancy(BaseModel):
    title: str = ""
    company: str = ""
    url: str = ""
    responsibilities: str = ""
    requirements: str = ""
    salary: str = ""
    recruiter_contact: str = ""


class JobSearchReport(BaseModel):
    executive_summary: str = ""
    company_profiles: list[CompanyProfile] = Field(default_factory=list)
    vacancies: list[Vacancy] = Field(default_factory=list)
    risks_and_conflicts: list[str] = Field(default_factory=list)
    best_matches: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Core tool logic  (standalone, no RunContext dependency)
# ---------------------------------------------------------------------------

async def _search_ddg(
    query: str, max_results: int = 10, retries: int = DDG_MAX_RETRIES
) -> list[dict]:
    for attempt in range(retries):
        try:
            loop = asyncio.get_running_loop()

            def _sync_search() -> list[dict]:
                with DDGS() as ddgs:
                    return list(ddgs.text(query, max_results=max_results))

            results = await loop.run_in_executor(None, _sync_search)
            return results
        except Exception as exc:
            if attempt < retries - 1:
                await asyncio.sleep(1)
            else:
                print(f"[DDG] search failed for '{query[:60]}': {exc}")
    return []


async def _search_site(site_url: str, query: str) -> list[dict]:
    """Run a single site‑scoped DDG search."""
    domain = urlparse(site_url).netloc.replace("www.", "")
    site_q = f"site:{domain} {query}"
    results = await _search_ddg(site_q, max_results=10)
    for r in results:
        r["source_site"] = site_url
    return results


async def _parallel_site_search(
    sites: list[str], query: str
) -> list[dict]:
    """Search multiple sites in parallel."""
    tasks = [_search_site(s, query) for s in sites]
    all_results = await asyncio.gather(*tasks, return_exceptions=True)
    flat: list[dict] = []
    for res in all_results:
        if isinstance(res, Exception):
            print(f"[site search] error: {res}")
            continue
        flat.extend(res)
    return flat


async def _scrape_url(url: str) -> dict:
    """Fetch and extract content from a single vacancy page."""
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/125.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml",
    }
    try:
        async with AsyncClient(timeout=HTTP_TIMEOUT, follow_redirects=True) as client:
            resp = await client.get(url, headers=headers)
            resp.raise_for_status()
    except (HTTPError, TimeoutException, OSError) as exc:
        return {"url": url, "error": str(exc)[:200]}

    soup = BeautifulSoup(resp.text, "lxml")

    title = ""
    h1 = soup.find("h1")
    if h1:
        title = h1.get_text(strip=True)
    if not title and soup.title:
        title = soup.title.get_text(strip=True)

    body = soup.find("body")
    text = body.get_text(separator="\n", strip=True) if body else ""

    lines = [ln for ln in text.split("\n") if len(ln) > 15]
    full_text = "\n".join(lines[:300])

    salary = _extract_salary(full_text)
    email = _extract_email(full_text)
    contact = _extract_contact_info(full_text, email)

    return {
        "url": url,
        "title": title[:300],
        "text": full_text[:5000],
        "salary": salary,
        "recruiter_contact": contact,
    }


def _extract_salary(text: str) -> str:
    patterns = [
        r"(?i)(\$|€|£|USD|EUR|GBP)\s*[\d,]+(?:k|K|,\d{3})?(?:\s*[-–to]+\s*\$?(?:[\d,]+(?:k|K)?)?)\s*(?:/|per)\s*(?:year|yr|annum|month|mo|hour|hr)",
        r"(?i)(?:salary|pay|compensation)[:\s]*[\$€£][\d,]+(?:k|K)?(?:\s*[-–to]+\s*[\$€£]?[\d,]+(?:k|K)?)?(?:\s*(?:/|per)\s*(?:year|yr|annum|month|hour|hr))?",
        r"(?i)[\$€£][\d,]+(?:k|K)?\s*[-–to]+\s*[\$€£]?[\d,]+(?:k|K)?",
    ]
    for pat in patterns:
        m = re.search(pat, text)
        if m:
            return m.group(0)[:120]
    return ""


def _extract_email(text: str) -> str:
    m = re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", text)
    return m.group(0) if m else ""


def _extract_contact_info(text: str, email: str) -> str:
    lines = text.split("\n")
    contact_lines = []
    keywords = ["recruiter", "contact", "apply to", "email", "hr@", "hiring"]
    for i, ln in enumerate(lines):
        if any(kw in ln.lower() for kw in keywords):
            start = max(0, i - 1)
            end = min(len(lines), i + 3)
            chunk = "\n".join(lines[start:end])
            if chunk not in contact_lines:
                contact_lines.append(chunk)
    combined = "; ".join(contact_lines[:3])
    if email and email not in combined:
        combined = f"{combined}; {email}" if combined else email
    return combined[:300]


async def _enrich_company(name: str) -> dict:
    """Search DDG for company info and careers page."""
    q = f"{name} company about careers"
    results = await _search_ddg(q, max_results=8)

    description = ""
    careers_url = ""
    location = ""

    for r in results:
        snippet = r.get("body", "")
        href = r.get("href", "")
        if not description and len(snippet) > 30:
            description = snippet[:500]
        if not careers_url and "career" in href.lower():
            careers_url = href
        if not location:
            loc_m = re.search(
                r"(?:based in|located in|headquarters?\s*(?:in|:)?)\s*([A-Z][A-Za-z\s]+(?:,\s*[A-Z]{2})?)",
                snippet,
                re.IGNORECASE,
            )
            if loc_m:
                location = loc_m.group(1).strip()[:100]

    return {
        "name": name,
        "description": description,
        "location": location,
        "careers_url": careers_url,
    }


def _classify_intent(query: str) -> str:
    """Simple keyword‑based intent classification."""
    q = query.lower()
    tech_keywords = [
        "python", "javascript", "react", "node", "golang", "rust", "java",
        "aws", "docker", "kubernetes", "devops", "backend", "frontend",
        "full.stack", "engineer", "developer", "sre", "data",
    ]
    company_keywords = [
        "at ", "company", "startup", "corp", "inc", "ltd", "gmbh",
    ]
    position_words = [
        "job", "position", "role", "vacancy", "opening", "hiring",
        "work", "remote", "senior", "junior", "lead", "manager",
    ]

    if any(kw in q for kw in position_words):
        return "Position"
    if any(kw in q for kw in tech_keywords):
        return "Technology"
    if any(kw in q for kw in company_keywords):
        return "Company"
    return "General"


# ---------------------------------------------------------------------------
# Pydantic AI Agent
# ---------------------------------------------------------------------------

system_prompt = textwrap.dedent("""\
You are a Deep Job Search Agent. Your task is to help the user find great job
opportunities matching their free‑text query.

AVAILABLE TOOLS
---------------
1. search_duckduckgo(query, max_results) — general web search via DDG.
2. search_job_boards(query, sites) — search specific job‑board domains in
   parallel using site:domain queries.
3. scrape_vacancy_page(url) — fetch and extract structured content from a
   single job vacancy URL.
4. enrich_company(company_name) — find company description, location and
   careers page via DDG.

WORKFLOW
--------
STEP 1 — Understand the query. Call search_duckduckgo to get a feel for the
         job landscape related to the user's request. Classify the intent as
         Position, Technology, Company, or General.

STEP 2 — Search job boards. Call search_job_boards with the user's query and
         the list of available sites (passed in the prompt or context).
         Collect all returned vacancy URLs.

STEP 3 — For each UNIQUE company mentioned in the results, call
         enrich_company to gather background info.

STEP 4 — For the top 3-5 most promising vacancy URLs, call
         scrape_vacancy_page to extract full details (title, responsibilities,
         requirements, salary, recruiter contact).

STEP 5 — Synthesise everything into a JobSearchReport with an executive
         summary, company profiles, vacancy details, any risks/conflicts, and
         a list of best‑matching vacancy URLs.

RULES
-----
- Always respect ctx.deps.visited_urls — never scrape the same URL twice.
- If a tool call fails, log the error and continue without crashing.
- Use parallel execution where possible (tools already parallelize
  internally).
- Rate‑limit with short delays between individual page scrapes.
""")

agent = Agent(
    os.environ.get("LLM_MODEL", DEFAULT_MODEL),
    deps_type=SearchState,
    output_type=JobSearchReport,
    system_prompt=system_prompt,
    model_settings={"temperature": 0.1, "max_tokens": 8192},
    retries=2,
    defer_model_check=True,
)


@agent.tool
async def search_duckduckgo(
    ctx: RunContext[SearchState],
    query: str,
    max_results: int = 10,
) -> list[dict]:
    """Search DuckDuckGo for the given query. Returns a list of result dicts
    with keys 'title', 'href', 'body'."""
    return await _search_ddg(query, max_results)


@agent.tool
async def search_job_boards(
    ctx: RunContext[SearchState],
    query: str,
    sites: list[str],
) -> list[dict]:
    """Search multiple job boards in parallel using site:domain queries.
    Accepts a list of site URLs and returns combined results."""
    return await _parallel_site_search(sites, query)


@agent.tool
async def scrape_vacancy_page(
    ctx: RunContext[SearchState],
    url: str,
) -> dict:
    """Fetch and extract structured content from a single job vacancy URL.
    Returns title, salary, recruiter_contact, and full text."""
    if url in ctx.deps.visited_urls:
        return {"url": url, "cached": True}
    ctx.deps.visited_urls.append(url)
    await asyncio.sleep(SCRAPE_DELAY)
    return await _scrape_url(url)


@agent.tool
async def enrich_company(
    ctx: RunContext[SearchState],
    company_name: str,
) -> dict:
    """Search the web for information about a company: description, location,
    and careers page URL."""
    return await _enrich_company(company_name)


# ---------------------------------------------------------------------------
# Deterministic orchestration (fallback / primary pipeline)
# ---------------------------------------------------------------------------

async def _build_report(
    query: str,
    intent: str,
    raw_results: list[dict],
    companies: list[dict],
    scraped: list[dict],
) -> JobSearchReport:
    """Compile all collected data into a structured JobSearchReport."""

    # Deduplicate companies by name
    seen_co: set[str] = set()
    company_profiles: list[CompanyProfile] = []
    for c in companies:
        name = c.get("name", "").strip()
        if name and name.lower() not in seen_co:
            seen_co.add(name.lower())
            company_profiles.append(
                CompanyProfile(
                    name=name,
                    description=c.get("description", ""),
                    location=c.get("location", ""),
                    careers_url=c.get("careers_url", ""),
                )
            )

    vacancies: list[Vacancy] = []
    for s in scraped:
        vacancies.append(
            Vacancy(
                title=s.get("title", ""),
                url=s.get("url", ""),
                salary=s.get("salary", ""),
                recruiter_contact=s.get("recruiter_contact", ""),
                requirements=_extract_requirements(s.get("text", "")),
            )
        )

    urls = [s.get("url", "") for s in scraped if s.get("url")]

    total_results = len(raw_results)
    total_companies = len(company_profiles)
    summary = (
        f"**Query:** {query}\n\n"
        f"**Intent classified as:** {intent}\n\n"
        f"**Search completed.** Found {total_results} raw results across "
        f"the selected job boards. Identified {total_companies} unique "
        f"companies and scraped {len(scraped)} vacancy pages in depth."
    )

    return JobSearchReport(
        executive_summary=summary,
        company_profiles=company_profiles,
        vacancies=vacancies,
        risks_and_conflicts=[],
        best_matches=urls[:5],
    )


def _extract_requirements(text: str) -> str:
    lines = text.split("\n")
    req_lines = []
    capture = False
    for ln in lines:
        lower = ln.lower().strip()
        if any(kw in lower for kw in ["requirement", "qualification", "you have", "what we look"]):
            capture = True
        if capture:
            if any(kw in lower for kw in ["responsibility", "benefit", "about us", "how to apply"]):
                capture = False
                continue
            if len(ln) > 10:
                req_lines.append(ln.strip())
    return "\n".join(req_lines[:15]) if req_lines else ""


# ---------------------------------------------------------------------------
# Main orchestration entry point
# ---------------------------------------------------------------------------

async def run_search(
    query: str,
    selected_sites: list[str],
) -> JobSearchReport:
    """Execute the full job search pipeline and return a structured report."""

    intent = _classify_intent(query)

    # 1. General DDG search for initial landscape
    ddg_results = await _search_ddg(query, max_results=10)

    # 2. Parallel site‑specific searches
    all_site_results = await _parallel_site_search(selected_sites, query)
    all_results = ddg_results + all_site_results

    # 3. Identify unique companies from results
    company_names: list[str] = []
    for r in all_results:
        snippet = r.get("body", "") + r.get("title", "")
        candidates = re.findall(r"([A-Z][a-z]+(?:\s[A-Z][a-z]+){0,3})", snippet)
        for c in candidates:
            if len(c) > 2 and c.lower() not in ("the", "this", "what", "your", "our", "when"):
                company_names.append(c)

    unique_names = list(dict.fromkeys(company_names))[:12]

    company_tasks = [_enrich_company(name) for name in unique_names]
    company_results = await asyncio.gather(*company_tasks, return_exceptions=True)
    valid_companies: list[dict] = []
    for cr in company_results:
        if isinstance(cr, Exception):
            print(f"[enrich] error: {cr}")
            continue
        valid_companies.append(cr)

    # 4. Collect vacancy URLs and scrape top ones
    vacancy_urls: list[str] = []
    for r in all_results:
        href = r.get("href", "")
        if href and urlparse(href).scheme in ("http", "https"):
            if href not in vacancy_urls:
                vacancy_urls.append(href)

    top_urls = vacancy_urls[:6]

    scraped: list[dict] = []
    for i, url in enumerate(top_urls):
        result = await _scrape_url(url)
        scraped.append(result)
        await asyncio.sleep(SCRAPE_DELAY)

    # 5. Build the report
    report = await _build_report(query, intent, all_results, valid_companies, scraped)
    return report


# ---------------------------------------------------------------------------
# Gradio UI
# ---------------------------------------------------------------------------

def build_ui(entries: list[SiteEntry]) -> gr.Blocks:
    site_names = [e["name"] for e in entries]
    site_urls = [e["url"] for e in entries]
    default_urls = site_urls[:]  # all selected by default

    with gr.Blocks(
        title="Deep Job Search Agent",
    ) as ui:
        gr.Markdown(
            "# 🔍 Deep Job Search Agent\n"
            "Enter a job query below and search across multiple job boards in parallel."
        )

        with gr.Row():
            with gr.Column(scale=2):
                query_input = gr.Textbox(
                    label="Job Query",
                    placeholder="e.g. senior python developer remote europe, or data scientist at fintech startups",
                    lines=2,
                )
            with gr.Column(scale=1):
                search_btn = gr.Button("Search", variant="primary", size="lg")

        with gr.Accordion("Job Boards to Search", open=False):
            site_checkboxes = gr.CheckboxGroup(
                choices=[(n, u) for n, u in zip(site_names, site_urls)],
                value=default_urls,
                label="Select sites",
            )

        status = gr.Markdown("Ready.")

        with gr.Tabs():
            with gr.Tab("Executive Summary & Best Matches"):
                summary_md = gr.Markdown("_Results will appear here._")

            with gr.Tab("Vacancies"):
                vacancies_json = gr.JSON(label="Vacancy Details")

            with gr.Tab("Company Profiles"):
                companies_json = gr.JSON(label="Company Profiles")

            with gr.Tab("Risks & Conflicts"):
                risks_md = gr.Markdown("_None identified._")

        # ------------------------------------------------------------------
        # Event handler
        # ------------------------------------------------------------------
        async def on_search(query: str, sites: list[str]):
            if not query.strip():
                return (
                    "Ready.",
                    "_Results will appear here._",
                    [],
                    [],
                    "_None identified._",
                )

            report = await run_search(query, sites or default_urls)

            summary_text = f"{report.executive_summary}\n\n"
            if report.best_matches:
                summary_text += "### ✅ Best Matches\n"
                for u in report.best_matches:
                    summary_text += f"- [{u}]({u})\n"

            v_json = [v.model_dump() for v in report.vacancies]
            c_json = [c.model_dump() for c in report.company_profiles]
            risks_text = "\n".join(
                f"- {r}" for r in report.risks_and_conflicts
            ) or "_None identified._"

            return (
                "✅ Search complete!",
                summary_text,
                v_json,
                c_json,
                risks_text,
            )

        search_btn.click(
            fn=on_search,
            inputs=[query_input, site_checkboxes],
            outputs=[status, summary_md, vacancies_json, companies_json, risks_md],
            queue=True,
        )

    return ui


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main():
    import sys

    if not os.path.exists(LIST_MD):
        print(f"ERROR: {LIST_MD} not found in current directory.", file=sys.stderr)
        sys.exit(1)

    entries = parse_list_md(LIST_MD)
    if not entries:
        print(f"ERROR: No entries found in {LIST_MD}.", file=sys.stderr)
        sys.exit(1)

    print(f"Loaded {len(entries)} entries from {LIST_MD}")

    # Quick API key check
    has_key = bool(
        os.environ.get("GOOGLE_API_KEY")
        or os.environ.get("GEMINI_API_KEY")
        or os.environ.get("OPENAI_API_KEY")
        or os.environ.get("ANTHROPIC_API_KEY")
    )
    if not has_key:
        print(
            "WARNING: No LLM API key found. The Pydantic AI Agent will not be "
            "used for synthesis. Set GOOGLE_API_KEY (recommended, free tier) "
            "or OPENAI_API_KEY for richer reports."
        )

    ui = build_ui(entries)
    ui.launch(
        server_name="0.0.0.0",
        server_port=7860,
        show_error=True,
        theme=gr.themes.Soft(),
        css="footer { display: none !important; }",
    )


if __name__ == "__main__":
    main()
