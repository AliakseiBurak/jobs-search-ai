"""Gradio Blocks UI for the Deep Job Search Agent."""

from __future__ import annotations

import gradio as gr

from ..models.site_entry import SiteEntry
from ..models.job_search_report import JobSearchReport
from ..orchestrator.search_orchestrator import SearchOrchestrator
from ..agent.job_search_agent import JobSearchAgent
from ..parsers.site_list_parser import SiteListParser


class GradioApp:
    """Builds and launches the Gradio web interface.

    Wires the search pipeline into a ``gr.Blocks`` layout with a query
    input, site-selection checkboxes, and tabbed result panels.
    """

    def __init__(
        self,
        orchestrator: SearchOrchestrator,
        agent: JobSearchAgent | None = None,
        parser: SiteListParser | None = None,
    ) -> None:
        """Initialise the UI.

        Args:
            orchestrator: The deterministic search pipeline.
            agent:        Optional Pydantic AI agent (for LLM‑powered runs).
            parser:       Optional site-list parser (falls back to no sites).
        """
        self._orchestrator: SearchOrchestrator = orchestrator
        self._agent: JobSearchAgent | None = agent
        self._parser: SiteListParser | None = parser

    @property
    def entries(self) -> list[SiteEntry]:
        """Site entries loaded from list.md (cached on first access)."""
        if self._parser is not None:
            return self._parser.parse()
        return []

    def build(self) -> gr.Blocks:
        """Construct and return the Gradio interface.

        Returns:
            A fully configured ``gr.Blocks`` instance.
        """
        entries = self.entries
        site_urls = [e.url for e in entries]

        with gr.Blocks(title="Deep Job Search Agent") as ui:
            gr.Markdown(
                "# 🔍 Deep Job Search Agent\n"
                "Enter a job query below and search across "
                "multiple job boards in parallel."
            )

            with gr.Row():
                with gr.Column(scale=2):
                    query_input = gr.Textbox(
                        label="Job Query",
                        placeholder=(
                            "e.g. senior python developer remote europe, "
                            "or data scientist at fintech startups"
                        ),
                        lines=2,
                    )
                with gr.Column(scale=1):
                    search_btn = gr.Button("Search", variant="primary", size="lg")

            with gr.Accordion("Job Boards to Search", open=False):
                site_checkboxes = gr.CheckboxGroup(
                    choices=[(e.name, e.url) for e in entries],
                    value=site_urls,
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

                report = await self._orchestrator.execute(
                    query, sites or site_urls
                )

                summary_text = report.executive_summary + "\n\n"
                if report.best_matches:
                    summary_text += "### ✅ Best Matches\n"
                    for u in report.best_matches:
                        summary_text += f"- [{u}]({u})\n"

                v_json = [v.model_dump() for v in report.vacancies]
                c_json = [c.model_dump() for c in report.company_profiles]
                risks_text = (
                    "\n".join(f"- {r}" for r in report.risks_and_conflicts)
                    or "_None identified._"
                )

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
