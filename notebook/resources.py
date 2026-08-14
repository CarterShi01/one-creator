"""Notebook-owned stable Resource provider."""

from __future__ import annotations


def templates():
    return [{"name": "notebook-document", "uriTemplate": "notebook://{path}",
             "title": "Notebook Markdown document", "mimeType": "text/markdown",
             "annotations": {"audience": ["assistant"], "priority": 0.6}}]


class NotebookResources:
    def __init__(self, manager):
        self.manager = manager

    def list_(self, *, visibility=None):
        del visibility
        result = self.manager.list_metadata()
        return {"resources": [{"uri": row["ref"],
                                "name": "notebook-" + row["path"].replace("/", "-"),
                                "title": "Notebook · " + row["path"],
                                "mimeType": "text/markdown",
                                "annotations": {"audience": ["assistant"], "priority": 0.6}}
                               for row in result["entries"]]}

    def read(self, uri, *, byte_budget=20000):
        row = self.manager.read(uri, byte_budget=byte_budget)
        block = {"uri": uri, "mimeType": "text/markdown", "text": row["body"],
                 "annotations": {"audience": ["assistant"], "priority": 0.6}}
        if row.get("truncated"):
            block["_meta"] = {"one-creator/truncated": True,
                              "one-creator/bytes": row.get("returned_bytes"),
                              "one-creator/size": row.get("bytes")}
        return {"contents": [block]}
