"""Compatibility Resource adapter for Project Intent's explicit oc_app model.

The MCP registrar owns the live handlers. This module remains for direct
callers and differential tests, but deliberately has no Manager/reflection
dependency.
"""
from __future__ import annotations

import json

import resource_contract as RESOURCE

ResourceNotFound = RESOURCE.ResourceNotFound

_TEMPLATES = (
    {"uriTemplate": "project-intent://{project}", "name": "project-intent-graph",
     "title": "Project Intent graph", "mimeType": "application/json"},
    {"uriTemplate": "project-intent://{project}/{node}", "name": "project-intent-node",
     "title": "Project Intent node", "mimeType": "application/json"},
)


def _repository():
    """Return the Project Intent Object DB adapter (the domain's truth port)."""
    # This is the same oc_store-backed authority used by the application Role;
    # the Resource provider reads it directly rather than reaching upward into
    # the Brain app composition layer.
    from oc_app.domains.project_intent.infrastructure import ObjectDbProjectIntentRepository
    return ObjectDbProjectIntentRepository()


def templates():
    return list(_TEMPLATES)


def list_(*, visibility="founder"):
    # The old surface has templates, not enumerable global graph instances.
    del visibility
    return []


def read(uri: str, *, visibility="founder"):
    if visibility != "founder":
        raise ResourceNotFound(uri)
    text = str(uri or "")
    prefix = "project-intent://"
    if not text.startswith(prefix):
        raise ResourceNotFound(uri)
    parts = text[len(prefix):].split("/")
    try:
        if len(parts) == 1 and parts[0]:
            from oc_app.domains.project_intent.models.graph import graph_view
            payload = graph_view(parts[0], _repository().nodes(parts[0]))
        elif len(parts) == 2 and all(parts):
            payload = _repository().node(text).model_dump(mode="json", exclude_none=True)
        else:
            raise ResourceNotFound(uri)
    except (KeyError, ValueError) as error:
        raise ResourceNotFound(uri) from error
    return {"contents": [{"uri": uri, "mimeType": "application/json",
                           "text": json.dumps(payload, ensure_ascii=False, indent=2),
                           "annotations": {"audience": ["assistant"]}}]}
