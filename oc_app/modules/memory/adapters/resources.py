"""Contexture resource presentation over the Memory application services.

The presentation belongs to the adapter boundary: `models` and `use_cases`
remain transport-free. Contexture can expose this object over MCP while the
same application services remain available to other delivery surfaces.
"""

from __future__ import annotations

from ..application import list_metadata, read
from ..application.ports import DocumentRepository


def templates() -> list[dict]:
    return [
        {"name": "global-memory", "uriTemplate": "memory://global/{name}", "title": "Global Memory", "mimeType": "text/markdown", "annotations": {"audience": ["assistant"], "priority": 0.9}},
        {"name": "project-memory", "uriTemplate": "memory://project/{project}", "title": "Project Memory", "mimeType": "text/markdown", "annotations": {"audience": ["assistant"], "priority": 0.7}},
        {"name": "task-context", "uriTemplate": "memory://project/{project}/tasks/{task}/context/{path}", "title": "Task Context", "mimeType": "text/markdown", "annotations": {"audience": ["assistant"], "priority": 0.5}},
    ]


class MemoryResources:
    def __init__(self, repository: DocumentRepository, *, allowed_projects: tuple[str, ...] = (), founder: bool = False) -> None:
        self._repository = repository
        self._allowed_projects = allowed_projects
        self._founder = founder

    def list_(self, *, visibility: str | None = None) -> dict:
        del visibility
        rows = list_metadata(self._repository, allowed_projects=self._allowed_projects, founder=self._founder)
        return {"resources": [{
            "uri": row["ref"], "name": row["ref"].replace("://", "-").replace("/", "-"),
            "title": ("Global Memory" if row["scope"] == "global" else "Project Memory") + " · " + str(row.get("name") or row.get("slug")),
            "mimeType": "text/markdown", "annotations": {"audience": ["assistant"], "priority": 0.9 if row["scope"] == "global" else 0.7},
        } for row in rows]}

    def read(self, uri: str, *, byte_budget: int = 256 * 1024) -> dict:
        row = read(self._repository, uri, allowed_projects=self._allowed_projects, founder=self._founder, byte_budget=byte_budget)
        block = {"uri": uri, "mimeType": "text/markdown", "text": row["body"], "annotations": {"audience": ["assistant"], "priority": 0.9 if row["scope"] == "global" else 0.7}}
        if row.get("truncated"):
            block["_meta"] = {"one-creator/truncated": True, "one-creator/bytes": row.get("returned_bytes"), "one-creator/size": row.get("bytes")}
        return {"contents": [block]}
