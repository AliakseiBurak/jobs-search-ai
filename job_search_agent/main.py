"""Application entry point — launch the Gradio UI."""

from __future__ import annotations

import os
import sys

import gradio as gr

from .config import LIST_MD, has_api_key
from .factory import create_app


def main() -> None:
    """Start the Deep Job Search Agent.

    Reads the site list from ``list.md``, initialises the DI container,
    and launches the Gradio web interface.
    """
    if not os.path.exists(LIST_MD):
        print(f"ERROR: {LIST_MD} not found in current directory.", file=sys.stderr)
        sys.exit(1)

    app = create_app(LIST_MD)
    entries = list(app.entries)
    if not entries:
        print(f"ERROR: No entries found in {LIST_MD}.", file=sys.stderr)
        sys.exit(1)

    print(f"Loaded {len(entries)} entries from {LIST_MD}")

    if not has_api_key():
        print(
            "WARNING: No LLM API key found. "
            "The Pydantic AI Agent will not be used for synthesis. "
            "Set GOOGLE_API_KEY (recommended, free tier) "
            "or OPENAI_API_KEY for richer reports."
        )

    ui = app.build()
    ui.launch(
        server_name="0.0.0.0",
        server_port=7860,
        show_error=True,
        theme=gr.themes.Soft(),
        css="footer { display: none !important; }",
    )


if __name__ == "__main__":
    main()
