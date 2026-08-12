"""MCP binding for `area://` and `goal://` resources.

Registration is now produced by reflection over `GoalManager`.

This module has shrunk from five hand-written `@mcp.resource` handlers down to a single
`reflect.register_resources` call. The URIs, metadata, and output are byte-for-byte
unchanged -- equivalence proof #3 pins this down item by item in
`tests/selftest_goal_reflect.py` (5 templates, an ordered list, and reads of 13 URIs).

`domains/goal/goal_resources.py` (the hand-written implementation) is still kept around
during this transitional period, for two reasons:
  1. `server.py` feeds it in as `extra_resource_modules` for `context://index`'s
     aggregation.
  2. It serves as a live baseline for the equivalence proof -- deleting it would leave
     comparisons only possible against a frozen snapshot, which is a weaker guarantee.
When it's eventually deleted, reason 1 should be repointed at reflection, and the proof
should switch to a structural assertion plus a frozen fixture.
"""
from __future__ import annotations

import citizen_reflect as reflect
import resource_contract as RESOURCE

import goal_resources                     # noqa: F401 -- server.py still pulls this in for context aggregation

ResourceSurfaceUnavailable = RESOURCE.ResourceSurfaceUnavailable


def register(mcp, *, io, principal, role, resources=None, cockpit_principals=None):
    from goal.manager import GoalManager
    return reflect.register_resources(mcp, GoalManager, io=io, principal=principal,
                                      role=role, cockpit_principals=cockpit_principals)
