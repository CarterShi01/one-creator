"""MCP binding for `area://` and `goal://` resources.

Registration is now produced by reflection off `GoalManager`.

This module has been reduced from five hand-written `@mcp.resource` handlers down to a single call to
`reflect.register_resources`. URI, metadata, and output are byte-for-byte unchanged -- equivalence
proof #3 pins this down case by case in `tests/selftest_goal_reflect.py` (5 templates, an ordered
list, and reads across 13 URIs).

`domains/goal/goal_resources.py` (the hand-written implementation) is still kept around during this
transitional period, for two reasons:
  1. `server.py` still feeds it to `context://index`'s aggregation as an `extra_resource_module`.
  2. It's the live baseline the equivalence proof compares against -- deleting it would force
     comparing against a frozen snapshot instead, which is a strictly weaker guarantee.
When it's finally deleted, reason 1 should be repointed at reflection, and the proof should switch to
a structural assertion plus a frozen fixture.
"""
from __future__ import annotations

import citizen_reflect as reflect
import resource_contract as RESOURCE

import goal_resources                     # noqa: F401 -- server.py still uses it for context aggregation

ResourceSurfaceUnavailable = RESOURCE.ResourceSurfaceUnavailable


def register(mcp, *, io, principal, role, resources=None, cockpit_principals=None):
    from goal.manager import GoalManager
    return reflect.register_resources(mcp, GoalManager, io=io, principal=principal,
                                      role=role, cockpit_principals=cockpit_principals)
