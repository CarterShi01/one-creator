"""Stable Notebook MCP resource presentation backed by oc_app use cases."""

from __future__ import annotations

from ..domain import notebook_ref, parse_notebook_ref
from ..application import list_metadata, read


def templates() -> list[dict]:
    return [{"name": "notebook-document", "uriTemplate": "notebook://{path}", "title": "Notebook Markdown document", "mimeType": "text/markdown", "annotations": {"audience": ["assistant"], "priority": 0.6}}]


class NotebookResources:
    def __init__(self, repository) -> None:
        self._repository = repository

    def list_(self, *, visibility: str | None = None) -> dict:
        del visibility
        result = list_metadata(self._repository)
        return {"resources": [{"uri": row["ref"], "name": "notebook-" + row["path"].replace("/", "-"), "title": "Notebook · " + row["path"], "mimeType": "text/markdown", "annotations": {"audience": ["assistant"], "priority": 0.6}} for row in result["entries"]]}

    def read(self, uri: str, *, visibility: str | None = None, byte_budget: int = 20_000) -> dict:
        del visibility
        path = parse_notebook_ref(uri)
        row = read(self._repository, notebook_ref(path), byte_budget)
        block = {"uri": uri, "mimeType": "text/markdown", "text": row["body"], "annotations": {"audience": ["assistant"], "priority": 0.6}}
        if row.get("truncated"):
            block["_meta"] = {"one-creator/truncated": True, "one-creator/bytes": row.get("returned_bytes"), "one-creator/size": row.get("bytes")}
        return {"contents": [block]}
