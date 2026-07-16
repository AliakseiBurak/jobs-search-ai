# Deep Job Search Agent

AI-powered job search assistant that searches multiple job boards in parallel, extracts vacancy details, enriches company profiles, and produces a structured report.

## Quick Start

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m job_search_agent.main
```

Open http://localhost:7860, enter a query (e.g. "senior python developer remote"), and hit Search.

## LLM Integration (optional)

For richer reports via the Pydantic AI agent (instead of the deterministic pipeline), set an API key:

```bash
export GOOGLE_API_KEY="..."   # Gemini — free tier available
# or
export OPENAI_API_KEY="..."
export LLM_MODEL="openai:gpt-4o-mini"
```

## Architecture

```
job_search_agent/
├── config.py                  # Constants
├── factory.py                 # DI container — wires all services
├── main.py                    # Entry point
├── models/                    # Pydantic DTOs
│   ├── site_entry.py
│   ├── search_state.py
│   ├── company_profile.py
│   ├── vacancy.py
│   └── job_search_report.py
├── parsers/                   # Input file parsing
│   └── site_list_parser.py
├── extractors/                # Regex text extraction
│   └── text_extractor.py
├── searchers/                 # DuckDuckGo search layer
│   ├── duckduckgo_searcher.py
│   └── site_searcher.py       (# Searcher protocol)
├── scrapers/                  # HTTP + BeautifulSoup
│   └── vacancy_scraper.py
├── classifiers/               # Intent classification
│   └── intent_classifier.py   (# Classifier protocol)
├── enrichers/                 # Company info lookup
│   └── company_enricher.py
├── agent/                     # Pydantic AI agent wrapper
│   ├── job_search_agent.py
│   └── report_builder.py
├── orchestrator/              # Deterministic pipeline
│   └── search_orchestrator.py
└── ui/                        # Gradio frontend
    └── gradio_app.py
```

Every class lives in its own file. Dependencies are injected via `factory.py` (no global singletons). Key interfaces use `typing.Protocol`.

## Pipeline Flow

1. **Intent Classification** — keywords classify the query as Position, Technology, Company, or General.
2. **Parallel Site Search** — `site:domain` queries run against every selected job board concurrently via `asyncio.gather`.
3. **Company Enrichment** — extracted company names are looked up via DDG for description, location, and careers URL.
4. **Vacancy Scraping** — top N vacancy URLs are fetched and parsed (httpx + BeautifulSoup) with rate-limiting.
5. **Report Assembly** — all data is compiled into a `JobSearchReport` (executive summary, company profiles, vacancies, risks, best matches).

## list.md

The file `list.md` contains 176+ job boards and companies used for site-scoped searches. Edit it to add or remove targets.
