"""OC-facing client for the dedicated, MCP-only Notebook Hermes."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from hermes.instances.conversation.client import ConversationHermesClient


_PROFILE = Path(__file__).parents[2] / "profiles" / "notebook-editor.md"
_RUNTIME = """\

Open the public `notebook` OC Role before every task and follow the returned
Authority instructions. Use only its read-only and mutating operations for
Vault data. Never probe a local Vault path, use generic filesystem/terminal
access, add another Obsidian MCP, or perform Git synchronization. The external
Agent package owns this prompt; OC Core does not publish a provider-specific
Team identity.
"""


def notebook_prompt() -> str:
    return _PROFILE.read_text(encoding="utf-8").strip() + _RUNTIME


def _notebook_instructions(_metadata: dict[str, Any]) -> str:
    return notebook_prompt()


class NotebookHermesClient(ConversationHermesClient):
    def __init__(self, base_url: str | None = None, api_key: str | None = None,
                 *, opener: Any | None = None) -> None:
        super().__init__(
            base_url if base_url is not None else os.environ.get("OC_NOTEBOOK_HERMES_URL", ""),
            api_key if api_key is not None else os.environ.get("OC_NOTEBOOK_HERMES_KEY", ""),
            opener=opener,
            session_prefix="oc_notebook_",
            source="oc-notebook-cockpit",
            toolsets=("oc-app",),
            instructions=_notebook_instructions,
            title_prefix="Notebook Hermes",
            user_agent="oc-app-notebook-assistant",
        )


__all__ = ["NotebookHermesClient", "notebook_prompt"]
