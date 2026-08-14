"""Public construction boundary for the federated Notebook authority."""

from __future__ import annotations

import os

from .adapters.markdown_git import MarkdownGitNotebook
from .manager import NotebookManager


def manager(*, root=None) -> NotebookManager:
    selected = root if root is not None else os.environ.get("OC_NOTEBOOK_DIR")
    return NotebookManager(MarkdownGitNotebook(selected))
