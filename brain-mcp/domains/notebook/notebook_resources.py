"""MCP Resource logic for stable notebook document addresses."""
from __future__ import annotations

from urllib.parse import unquote

import notebook_tools as NB
import resource_contract as RESOURCE

ResourceNotFound = RESOURCE.ResourceNotFound


def templates():
    return [{
        "uriTemplate": "notebook://{path}",
        "name": "notebook-document",
        "title": "Notebook markdown document",
        "mimeType": "text/markdown",
        "annotations": {"audience": ["assistant"], "priority": 0.6},
    }]


def list_(*, visibility="founder"):
    payload = NB.list_()
    resources = []
    for path in payload.get("files") or []:
        path = path.replace("\\", "/")
        resources.append({
            "uri": "notebook://%s" % path,
            "name": "notebook-%s" % path.replace("/", "-"),
            "title": "Notebook · %s" % path,
            "mimeType": "text/markdown",
            "annotations": {"audience": ["assistant"], "priority": 0.6},
        })
    return {"resources": resources}


def read(uri: str, *, visibility="founder"):
    path = _path_from_uri(uri)
    if not path:
        raise ResourceNotFound(uri)
    payload = NB.read(path)
    if payload.get("error"):
        raise ResourceNotFound(uri)
    return {"contents": [{
        "uri": uri,
        "mimeType": "text/markdown",
        "text": payload.get("content") or "",
        "annotations": {"audience": ["assistant"], "priority": 0.6},
    }]}


def _path_from_uri(uri):
    prefix = "notebook://"
    if not str(uri or "").startswith(prefix):
        return None
    rest = uri[len(prefix):].lstrip("/")
    path = unquote(rest)
    return path or None
