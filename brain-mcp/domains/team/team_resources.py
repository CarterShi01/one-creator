"""MCP Resource logic for the team read surface.

This module is deliberately pure Python: it reuses the existing team read
functions and only maps stable `team://` addresses to their current tool
equivalents. Query-shaped `team_roster(...)` calls stay tools.
"""
from __future__ import annotations

import json
from urllib.parse import unquote

import resource_contract as RESOURCE
import routing as ROUTING
import team_tools as TEAM

ResourceNotFound = RESOURCE.ResourceNotFound


_TEMPLATES = [
    {
        # ★ B4 G7:反射把每个带 address 的 @read 都当模板发,静态地址也在内。
        #   `team://roster` 本来就在 `list_()` 里,只是旧手写 templates() 漏了它。
        "uriTemplate": "team://roster",
        "name": "team-roster",
        "title": "Team roster",
        "mimeType": "application/json",
        "annotations": {"audience": ["assistant"], "priority": 0.7},
    },
    {
        "uriTemplate": "team://surface/{project}",
        "name": "team-surface-project",
        "title": "Team routing surface for a project",
        "mimeType": "application/json",
        "annotations": {"audience": ["assistant"], "priority": 0.8},
    },
    {
        "uriTemplate": "team://surface/{project}/{scope}",
        "name": "team-surface-project-scope",
        "title": "Team routing surface for a project scope",
        "mimeType": "application/json",
        "annotations": {"audience": ["assistant"], "priority": 0.8},
    },
    {
        "uriTemplate": "team://roster/{role}",
        "name": "team-roster-role",
        "title": "Team roster role record",
        "mimeType": "application/json",
        "annotations": {"audience": ["assistant"], "priority": 0.7},
    },
    {
        "uriTemplate": "team://resources/{project}/{hand}",
        "name": "team-resource-candidates",
        "title": "Project resource candidates for a hand",
        "mimeType": "application/json",
        "annotations": {"audience": ["assistant"], "priority": 0.6},
    },
]


def templates():
    return [dict(t) for t in _TEMPLATES]


def list_(*, visibility="founder"):
    roles = TEAM.roster_query().get("roles") or []
    resources = [{
        "uri": "team://roster",
        "name": "team-roster",
        "title": "Team roster",
        "mimeType": "application/json",
        "annotations": {"audience": ["assistant"], "priority": 0.7},
    }]
    for role in roles:
        name = (role or {}).get("name")
        if name:
            resources.append({
                "uri": "team://roster/%s" % name,
                "name": "team-roster-%s" % name,
                "title": "Team role · %s" % name,
                "mimeType": "application/json",
                "annotations": {"audience": ["assistant"], "priority": 0.7},
            })
    return {"resources": resources}


def read(uri: str, *, visibility="founder"):
    parts = _parts(uri)
    if not parts:
        raise ResourceNotFound(uri)

    kind = parts[0]
    if kind == "surface" and len(parts) in (2, 3):
        project = parts[1]
        scope = parts[2] if len(parts) == 3 else None
        roster = (TEAM.scoped_roster(project, scope)
                  if scope and hasattr(TEAM, "scoped_roster")
                  else TEAM.project_roster(project)
                  if hasattr(TEAM, "project_roster")
                  else TEAM._load_roster())
        return _json(uri, ROUTING.routing_surface(roster))

    if kind == "roster" and len(parts) in (1, 2):
        role = parts[1] if len(parts) == 2 else None
        payload = TEAM.roster_query(role=role)
        if role and payload.get("error"):
            raise ResourceNotFound(uri)
        return _json(uri, payload)

    if kind == "resources" and len(parts) == 3:
        payload = TEAM.project_resource_candidates(parts[1], parts[2])
        return _json(uri, payload)

    raise ResourceNotFound(uri)


def _parts(uri):
    if not str(uri or "").startswith("team://"):
        return []
    rest = uri[len("team://"):]
    if not rest or rest.startswith("/"):
        return []
    parts = [unquote(p) for p in rest.split("/") if p]
    return parts


def _json(uri, payload):
    return {"contents": [{
        "uri": uri,
        "mimeType": "application/json",
        "text": json.dumps(payload, ensure_ascii=False, indent=2),
        "annotations": {"audience": ["assistant"], "priority": 0.7},
    }]}
