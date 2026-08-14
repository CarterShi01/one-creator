"""Stable Memory Resource templates and owner-provided read logic."""

from __future__ import annotations


def templates():
    return [
        {"name": "global-memory", "uriTemplate": "memory://global/{name}",
         "title": "Global Memory", "mimeType": "text/markdown",
         "annotations": {"audience": ["assistant"], "priority": 0.9}},
        {"name": "project-memory", "uriTemplate": "memory://project/{project}",
         "title": "Project Memory", "mimeType": "text/markdown",
         "annotations": {"audience": ["assistant"], "priority": 0.7}},
    ]


class MemoryResources:
    def __init__(self, manager, *, allowed_projects=(), founder=False):
        self.manager = manager
        self.allowed_projects = tuple(allowed_projects)
        self.founder = bool(founder)

    def list_(self, *, visibility=None):
        del visibility
        rows = self.manager.list_metadata(allowed_projects=self.allowed_projects,
                                          founder=self.founder)
        return {"resources": [{
            "uri": row["ref"],
            "name": row["ref"].replace("://", "-").replace("/", "-"),
            "title": ("Global Memory" if row["scope"] == "global" else "Project Memory")
                     + " · " + str(row.get("name") or row.get("slug")),
            "mimeType": "text/markdown",
            "annotations": {"audience": ["assistant"],
                            "priority": 0.9 if row["scope"] == "global" else 0.7},
        } for row in rows]}

    def read(self, uri, *, byte_budget=256 * 1024):
        row = self.manager.read(uri, allowed_projects=self.allowed_projects,
                                founder=self.founder, byte_budget=byte_budget)
        block = {"uri": uri, "mimeType": "text/markdown", "text": row["body"],
                 "annotations": {"audience": ["assistant"],
                                 "priority": 0.9 if row["scope"] == "global" else 0.7}}
        if row.get("truncated"):
            block["_meta"] = {"one-creator/truncated": True,
                              "one-creator/bytes": row.get("returned_bytes"),
                              "one-creator/size": row.get("bytes")}
        return {"contents": [block]}
