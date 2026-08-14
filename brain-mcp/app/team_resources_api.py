"""MCP binding for `team://` resources.

Registration is now produced by reflecting over `TeamManager` instead of
hand-written per-resource handlers.

This module went from five hand-written `@mcp.resource` handlers to a
single `reflect.register_resources` call. URI, metadata, and output are
**byte-for-byte unchanged** -- parity proof #3 was checked line-by-line
in a shadow comparison: of 134 (URI x visibility) combinations, 116
matched byte-for-byte (including 12 negative cases where an illegal
selector still raises), and the remaining 18 differed **only** in the
`write-design-doc` and `write-prd` skills (a declared-data change from
`eeb0e76f` registering them into the catalog, not surface drift).

`domains/team/team_resources.py` (the hand-written implementation) **is
still around during the migration**, for the same reasons as the
project-resources migration:
  1. `server.py` still feeds it to `context://index` as an
     its own Authority registration
  2. it's the **live baseline** for the parity proof -- removing it
     would leave only a frozen snapshot to compare against, a weaker
     guarantee
When it's eventually removed, step 1 should be repointed at reflection
and the proof should become a structural assertion plus a frozen
fixture.
"""
from __future__ import annotations

import citizen_reflect as reflect
import resource_contract as RESOURCE

import team_resources                     # noqa: F401 -- server.py still uses it for context aggregation

ResourceSurfaceUnavailable = RESOURCE.ResourceSurfaceUnavailable


def register(mcp, *, io, principal, role, resources=None, cockpit_principals=None):
    from team.manager import TeamManager
    return reflect.register_resources(mcp, TeamManager, io=io, principal=principal,
                                      role=role, cockpit_principals=cockpit_principals)
