"""Notebook Authority façade."""

from __future__ import annotations

from .adapters.markdown_git import NotebookUnavailable
from .model import parse_notebook_ref


class NotebookNotFound(FileNotFoundError):
    pass


class NotebookManager:
    def __init__(self, notebook):
        self.notebook = notebook

    def list_metadata(self, *, limit=300):
        return self.notebook.list_metadata(limit=limit)

    def search(self, query, *, limit=40):
        return self.notebook.search(query, limit=limit)

    def read(self, uri_or_path, *, byte_budget=20000):
        try:
            path = (parse_notebook_ref(uri_or_path)
                    if str(uri_or_path).startswith("notebook://") else uri_or_path)
            return self.notebook.read(path, byte_budget=byte_budget)
        except (FileNotFoundError, UnicodeError) as error:
            raise NotebookNotFound(uri_or_path) from error

    def notebook_capture(self, **request):
        return self.notebook.capture(**request)

    def capture(self, **request):
        """Compatibility name; the declared mutation is ``notebook_capture``."""
        return self.notebook_capture(**request)
