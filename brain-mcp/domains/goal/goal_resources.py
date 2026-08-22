"""Compatibility facade for callers not yet moved to ``goal_resources_api``.

The authoritative implementation is ``oc_app``'s Goal repository/resource
adapter.  This module deliberately retains only the former import surface; it
must never import the retired Goal citizen/reflection implementation.
"""
from __future__ import annotations

import json

import resource_contract as RESOURCE
import oc_app_bridge
import egress

ResourceNotFound = RESOURCE.ResourceNotFound


def templates():
    return [
        {"uriTemplate": "area://index", "name": "area-index"},
        {"uriTemplate": "goal://index", "name": "goal-index"},
        {"uriTemplate": "goal://focus", "name": "goal-focus"},
        {"uriTemplate": "area://{area}", "name": "area-declaration"},
        {"uriTemplate": "goal://{goal}", "name": "goal-declaration"},
        {"uriTemplate": "goal://{goal}/context", "name": "goal-context"},
        {"uriTemplate": "goal://{goal}/session", "name": "goal-session"},
    ]


def list_(*, visibility="founder"):
    del visibility
    resources = [{"uri": "area://index", "name": "area-index"},
                 {"uri": "goal://index", "name": "goal-index"},
                 {"uri": "goal://focus", "name": "goal-focus"}]
    surface = _surface()
    resources.extend({"uri": "area://%s" % row["slug"], "name": "area-declaration"}
                     for row in surface.areas()["areas"] if row.get("slug"))
    resources.extend({"uri": "goal://%s" % row["slug"], "name": "goal-declaration"}
                     for row in surface.goals()["goals"] if row.get("slug"))
    return {"resources": resources}


def read(uri: str, *, visibility="founder"):
    value = str(uri or "")
    surface = _surface()
    if value == "area://index":
        return _json_resource(value, surface.areas())
    if value == "goal://index":
        return _json_resource(value, surface.goals())
    if value == "goal://focus":
        if visibility != "founder":
            raise ResourceNotFound(value)
        return _json_resource(value, surface.focus())
    if value.startswith("area://") and "/" not in value[len("area://"):]:
        return _json_resource(value, surface.area(value[len("area://"):]))
    if value.startswith("goal://") and "/" not in value[len("goal://"):]:
        return _json_resource(value, surface.goal(value[len("goal://"):]))
    raise ResourceNotFound(value)


def _json_resource(uri, value):
    return {"contents": [{"uri": uri, "mimeType": "application/json",
                           "text": json.dumps(value, ensure_ascii=False, indent=2)}]}


def _surface():
    return oc_app_bridge.goal_resources(area_record=egress.area_record, goal_record=egress.goal_record)
