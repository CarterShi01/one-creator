"""MCP binding for `area://` and `goal://` resources.

Registration is now produced by reflection off `GoalManager`.

This module has been reduced from five hand-written `@mcp.resource` handlers down to a single call to
`reflect.register_resources`. URI, metadata, and output are byte-for-byte unchanged -- equivalence
proof #3 pins this down case by case in `tests/selftest_goal_reflect.py` (5 templates, an ordered
list, and reads across 13 URIs).

The owner Resource surface is registered directly; no global Resource aggregator
or compatibility index participates in discovery.
"""
from __future__ import annotations

import citizen_reflect as reflect
import resource_contract as RESOURCE

ResourceSurfaceUnavailable = RESOURCE.ResourceSurfaceUnavailable


def register(mcp, *, io, principal, role, resources=None, cockpit_principals=None):
    from goal.manager import GoalManager
    return reflect.register_resources(mcp, GoalManager, io=io, principal=principal,
                                      role=role, cockpit_principals=cockpit_principals)
