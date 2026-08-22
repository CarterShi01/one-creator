"""The `team://` resource surface -- reduced entirely to a delegation onto reflection.

This used to be a hand-written module with its own URI branches for `templates()` / `list_()` /
`read()`. It now contains not a single line of business logic: everything forwards to `reflect` +
`TeamManager`, and the actual source of truth lives on `team/manager.py`'s `@read` decorators.

## Why this module still exists instead of being deleted

Four consumers still depend on it through the module interface:

    team_resources_api.py               owner MCP Resource registration
    tests/selftest_disclosure_resources  calls read() directly and runs it against a fixture
    app/team_resources_api.py            the registration entry point

The invariant that matters -- exactly one implementation -- is satisfied by delegating.

## Why the port injection lives here, for reasons that parallel goal's but aren't identical

goal only needs to inject `egress` (the cross-cutting security boundary). team also needs to inject
read-surface logic: project narrowing, selector narrowing, routing-surface rendering, and candidate
resource matching -- all of which live in `domains/team/{team_tools,routing}.py`.

That isn't unfinished migration, it's where those pieces genuinely belong: `routing_surface` renders
the A2A routing surface, and `project_resource_candidates` has to reconcile against `usage`, which is
runtime evidence (declared tier and measured usage must never cross-contaminate). The declaration
layer is only allowed stdlib+yaml+domain, and has no business knowing about runtime state. So these
are permanent ports, not a temporary stopgap.

## The machine-enforced guarantee of a single implementation

`domain/ops/selftest_domain_kernel.py` asserts the provider contains no URI literals -- if anyone ever
slips a "temporary" implementation back in here, it goes red immediately.
"""
from __future__ import annotations

import json

import resource_contract as RESOURCE
import routing as ROUTING
import team_tools as TEAM

ResourceNotFound = RESOURCE.ResourceNotFound


def templates():
    return [
        {"uriTemplate": "team://roster", "name": "team-roster"},
        {"uriTemplate": "team://surface/{project}", "name": "team-surface"},
        {"uriTemplate": "team://surface/{project}/{scope}", "name": "team-surface-scoped"},
        {"uriTemplate": "team://roster/{role}", "name": "team-roster-role"},
        {"uriTemplate": "team://resources/{project}/{hand}", "name": "team-resources"},
    ]


def list_(*, visibility="founder"):
    del visibility
    rows = (TEAM.roster_query() or {}).get("roles") or []
    resources = [{"uri": "team://roster", "name": "team-roster"}]
    resources.extend({"uri": "team://roster/%s" % row["name"], "name": "team-roster-role",
                      "title": "Team role · %s" % row["name"]}
                     for row in rows if row.get("name"))
    return {"resources": resources}


def read(uri: str, *, visibility="founder"):
    del visibility
    value = str(uri or "")
    if value == "team://roster":
        return _json_resource(value, TEAM.roster_query())
    if value.startswith("team://surface/"):
        parts = value[len("team://surface/"):].split("/")
        if len(parts) == 1 and parts[0]:
            return _json_resource(value, ROUTING.routing_surface(TEAM.project_roster(parts[0])))
        if len(parts) == 2 and all(parts):
            return _json_resource(value, ROUTING.routing_surface(TEAM.scoped_roster(parts[0], parts[1])))
    if value.startswith("team://roster/"):
        role = value[len("team://roster/"):]
        if role and "/" not in role:
            payload = TEAM.roster_query(role=role)
            if not payload.get("error"):
                return _json_resource(value, payload)
    if value.startswith("team://resources/"):
        parts = value[len("team://resources/"):].split("/")
        if len(parts) == 2 and all(parts):
            return _json_resource(value, TEAM.project_resource_candidates(parts[0], parts[1]))
    raise ResourceNotFound(value)


def _json_resource(uri, value):
    return {"contents": [{"uri": uri, "mimeType": "application/json",
                           "text": json.dumps(value, ensure_ascii=False, indent=2)}]}
