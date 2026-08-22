"""MCP binding for Goal-owned resources during the ``oc_app`` cutover.

Five declaration reads (Area, Goal and Focus) now obtain truth through
``oc_app``. Goal Context/Session stay on their legacy compiler until their
replacement is complete; keeping that split explicit prevents a partial
compiler rewrite from changing a stable URI contract.
"""
from __future__ import annotations

import json

import egress
import oc_app_bridge
import resource_contract as RESOURCE

ResourceSurfaceUnavailable = RESOURCE.ResourceSurfaceUnavailable


def register(mcp, *, io, principal, role, resources=None, cockpit_principals=None):
    if not hasattr(mcp, "resource"):
        raise ResourceSurfaceUnavailable("FastMCP instance has no .resource(); Goal resources cannot be registered.")
    del resources
    if cockpit_principals is None:
        import surface
        cockpit_principals = surface.cockpit_principals()
    visibility = RESOURCE.visibility(principal, role, cockpit_principals)

    def migrated():
        return oc_app_bridge.goal_resources(area_record=egress.area_record, goal_record=egress.goal_record)

    def encode(value):
        return json.dumps(value, ensure_ascii=False, indent=2)

    @mcp.resource("area://index")
    async def areas():
        return await io(lambda: encode(migrated().areas()))

    @mcp.resource("goal://index")
    async def goals():
        return await io(lambda: encode(migrated().goals()))

    @mcp.resource("goal://focus")
    async def focus():
        if visibility != "founder":
            raise ValueError("resource not found: goal://focus")
        return await io(lambda: encode(migrated().focus()))

    @mcp.resource("area://{area}")
    async def area(area: str):
        try:
            return await io(lambda: encode(migrated().area(area)))
        except KeyError as error:
            raise ValueError("resource not found: area://%s" % area) from error

    @mcp.resource("goal://{goal}")
    async def goal(goal: str):
        try:
            return await io(lambda: encode(migrated().goal(goal)))
        except KeyError as error:
            raise ValueError("resource not found: goal://%s" % goal) from error

    @mcp.resource("goal://{goal}/context")
    async def goal_context(goal: str):
        from oc_app.domains.goal.models.repository import NotFoundError
        try:
            return await io(lambda: encode(oc_app_bridge.goal_context(goal)))
        except NotFoundError as error:
            raise ValueError("resource not found: goal://%s/context" % goal) from error

    @mcp.resource("goal://{goal}/session")
    async def goal_session(goal: str):
        from oc_app.domains.goal.models.repository import NotFoundError
        try:
            return await io(lambda: encode(oc_app_bridge.goal_session(goal, goal_record=egress.goal_record)))
        except NotFoundError as error:
            raise ValueError("resource not found: goal://%s/session" % goal) from error

    return {"templates": 7, "visibility": visibility,
            "cutover": ("area://index", "goal://index", "goal://focus", "area://{area}", "goal://{goal}",
                        "goal://{goal}/context", "goal://{goal}/session")}
