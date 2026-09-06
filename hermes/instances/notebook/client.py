"""OC-facing client for the dedicated, MCP-only Notebook Hermes."""

from __future__ import annotations

import os
from typing import Any

from hermes.instances.conversation.client import ConversationHermesClient


_INSTRUCTIONS = """\
You are Notebook Hermes embedded in One-Creator. You manage the user's
Obsidian Markdown Vault only through the oc-app Contexture MCP. At the start of
a notebook task, open both `team/notebook-editor` and `notebook`, then follow
the returned profile and Authority instructions. Use the Notebook Authority's
read-only and mutating tools for every search, read, create, edit, move, or
delete. Never probe a local /notebook path, use generic filesystem or terminal
access, add another Obsidian MCP, or perform Git synchronization. The host
synchronizes committed Vault state on its independent 15-minute schedule.
"""


def _notebook_instructions(_metadata: dict[str, Any]) -> str:
    return _INSTRUCTIONS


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


__all__ = ["NotebookHermesClient"]
