"""MCP Resource logic for OC Area/Goal declarations."""
from __future__ import annotations

import json
import os
from urllib.parse import unquote

import yaml

import _repo
import egress as W
import resource_contract as RESOURCE

ResourceNotFound = RESOURCE.ResourceNotFound


def templates():
    return [
        {
            "uriTemplate": "area://index",
            "name": "area-index",
            "title": "OC area declaration index",
            "mimeType": "application/json",
            "annotations": {"audience": ["assistant"], "priority": 0.8},
        },
        {
            "uriTemplate": "area://{area}",
            "name": "area-declaration",
            "title": "OC area declaration",
            "mimeType": "application/json",
            "annotations": {"audience": ["assistant"], "priority": 0.8},
        },
        {
            "uriTemplate": "goal://index",
            "name": "goal-index",
            "title": "OC goal declaration index",
            "mimeType": "application/json",
            "annotations": {"audience": ["assistant"], "priority": 0.8},
        },
        {
            "uriTemplate": "goal://{goal}",
            "name": "goal-declaration",
            "title": "OC goal declaration",
            "mimeType": "application/json",
            "annotations": {"audience": ["assistant"], "priority": 0.8},
        },
        {
            "uriTemplate": "goal://focus",
            "name": "goal-focus",
            "title": "Current OC focus declaration",
            "mimeType": "application/json",
            "annotations": {"audience": ["assistant"], "priority": 0.9},
        },
    ]


def list_(*, visibility="founder"):
    resources = [
        _listed("area://index", "area-index", "领域声明索引", 0.8),
        _listed("goal://index", "goal-index", "目标声明索引", 0.8),
    ]
    if visibility == "founder":
        resources.append(_listed("goal://focus", "goal-focus", "当前焦点声明", 0.9))
    for area in _areas():
        slug = area.get("slug")
        if slug:
            resources.append(_listed("area://%s" % slug, "area-%s" % slug,
                                     "领域声明 · %s" % (area.get("title") or slug), 0.8))
    for goal in _goals():
        slug = goal.get("slug")
        if slug:
            resources.append(_listed("goal://%s" % slug, "goal-%s" % slug,
                                     "目标声明 · %s" % (goal.get("title") or slug), 0.8))
    return {"resources": resources}


def read(uri: str, *, visibility="founder"):
    if uri == "area://index":
        areas = [_area_record(a) for a in _areas()]
        return _json(uri, {"count": len(areas),
                           "active_budget_sum": sum(a.get("budget") or 0
                                                    for a in areas
                                                    if a.get("status") == "active"),
                           "areas": areas})
    if uri == "goal://index":
        goals = [_goal_record(g) for g in _goals()]
        return _json(uri, {"count": len(goals), "goals": goals})
    if uri == "goal://focus":
        if visibility != "founder":
            raise ResourceNotFound(uri)
        return _json(uri, _focus())

    area = _one_part(uri, "area://")
    if area:
        for item in _areas():
            if item.get("slug") == area:
                return _json(uri, _area_record(item))
        raise ResourceNotFound(uri)

    goal = _one_part(uri, "goal://")
    if goal:
        for item in _goals():
            if item.get("slug") == goal:
                return _json(uri, _goal_record(item))
        raise ResourceNotFound(uri)

    raise ResourceNotFound(uri)


def _listed(uri, name, title, priority):
    return {
        "uri": uri,
        "name": name,
        "title": title,
        "mimeType": "application/json",
        "annotations": {"audience": ["assistant"], "priority": priority},
    }


def _areas():
    return list(_load_view().get("areas") or [])


def _goals():
    return list(_load_view().get("goals") or [])


def _area_record(area):
    return W.area_record(area)


def _goal_record(goal):
    return W.goal_record(goal)


def _focus():
    path = os.environ.get("OC_GOAL_FOCUS")
    if path:
        focus = os.path.abspath(os.path.expanduser(path))
    else:
        focus = os.path.join(_repo.REPO, "goal", "core", "focus.yaml")
    try:
        with open(focus, encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    except OSError as exc:
        raise ResourceNotFound("goal://focus") from exc


def _load_view():
    path = os.environ.get("OC_PROJECT_DECL")
    if path:
        view = os.path.abspath(os.path.expanduser(path))
    else:
        view = os.path.join(_repo.REPO, "project", ".gen", "projects.v1.json")
    try:
        with open(view, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError) as exc:
        raise RuntimeError("project declaration view is unavailable: %s" % view) from exc


def _one_part(uri, prefix):
    if not str(uri or "").startswith(prefix):
        return None
    rest = uri[len(prefix):]
    parts = [unquote(p) for p in rest.split("/") if p]
    if len(parts) != 1 or parts[0] in ("index", "focus"):
        return None
    return parts[0]


def _json(uri, payload):
    return {"contents": [{
        "uri": uri,
        "mimeType": "application/json",
        "text": json.dumps(payload, ensure_ascii=False, indent=2),
        "annotations": {"audience": ["assistant"], "priority": 0.8},
    }]}
