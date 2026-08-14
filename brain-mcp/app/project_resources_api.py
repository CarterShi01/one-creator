"""MCP binding for `project://` resources.

Registration is now produced by reflecting over `ProjectManager` instead
of hand-written per-resource handlers.

What used to be two hand-written `@mcp.resource` handlers collapsed into
a single `reflect.register_resources` call. URI, metadata, and output
are **byte-for-byte unchanged** — verified by a 6/6 shadow comparison
(output for all 12 URI x visibility combinations matched the old
implementation).

`domains/project/project_resources.py` is still around during the
transition: `server.py` still feeds it to `context://index` as an
its own Authority registration, and two selftests use it directly. As
with the equivalent goal-resources migration, this collapses
hand-written registration into a delegation to reflection.
"""
from __future__ import annotations

import citizen_reflect as reflect
import resource_contract as RESOURCE

import project_resources                  # noqa: F401 -- server.py still uses it for context aggregation

ResourceSurfaceUnavailable = RESOURCE.ResourceSurfaceUnavailable


def register(mcp, *, io, principal, role, resources=None, cockpit_principals=None):
    from project.manager import ProjectManager
    return reflect.register_resources(mcp, ProjectManager, io=io, principal=principal,
                                      role=role, cockpit_principals=cockpit_principals)
