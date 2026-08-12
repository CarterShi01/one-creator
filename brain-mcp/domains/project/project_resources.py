"""The resource surface for `project://` -- **collapsed into a delegation
to reflection.**

This used to be roughly 130 lines of hand-written implementation
(`templates()` / `list_()` / `read()`, each with its own URI branch, plus
`_project_record` for egress redaction). Now **only the egress redaction
is a real implementation**; everything else forwards to `citizen_reflect`
+ `ProjectManager`, with the actual source of truth living on
`project/manager.py`'s `@read` decorator.

## Why `_project_record` still lives here

It performs **egress redaction** (a constructive allowlist, plus
stripping `description`/`members` based on visibility) -- a cross-cutting
security boundary owned by brain-mcp, not any single citizen.
`ProjectManager` consumes it through a port rather than carrying a second
copy of its own.

## Why the whole module isn't deleted

Four consumers still use it through the module interface: the
`context://index` aggregation at `server.py:163`, two selftests, and the
registration entrypoint. As with the equivalent goal-resources migration,
keeping a zero-business-logic adapter around is safer than touching all
four consumers just to delete it.
"""
from __future__ import annotations

import citizen_reflect as reflect
import resource_contract as RESOURCE

ResourceNotFound = RESOURCE.ResourceNotFound

_FIELDS = ("slug", "board", "title", "category", "area", "description",
           "division", "exposure", "goals", "members")


def _manager():
    """Fetches ProjectManager, and as a side effect makes sure the egress port has been injected (same pattern as goal_resources)."""
    from project.manager import ProjectManager, configure_ports
    configure_ports(project_record=_project_record)
    return ProjectManager


def templates():
    return reflect.resource_templates(_manager())


def list_(*, visibility="founder"):
    return reflect.resource_list(_manager(), visibility=visibility)


def read(uri: str, *, visibility="founder"):
    return reflect.read_uri(_manager(), uri, visibility=visibility)


def _project_record(project, *, visibility):
    """Egress redaction -- **the only real implementation in this module**,
    see the module docstring.

    Constructive: only what's explicitly picked survives. Non-founders
    never see a private project's description, nor its member list.
    """
    raw = {k: project.get(k) for k in _FIELDS if k in project}
    raw.setdefault("board", raw.get("slug"))
    raw["exposure"] = "public" if raw.get("exposure") == "public" else "private"
    if raw["exposure"] != "public" and visibility != "founder":
        raw.pop("description", None)
    if visibility != "founder":
        raw.pop("members", None)
    return raw


def _load_projects():
    """Normalized project row (still used by tests and aggregation)."""
    from project.manager import _rows
    return _rows()
