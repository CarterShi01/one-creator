"""Public read boundary for Goal and Area declarations."""

import os

import yaml


HERE = os.path.dirname(os.path.abspath(__file__))
CORE = os.path.join(HERE, "core")


def _items(filename, key):
    path = os.path.join(CORE, filename)
    with open(path, encoding="utf-8") as stream:
        document = yaml.safe_load(stream) or {}
    return [dict(item) for item in document.get(key, []) or []]


def goals():
    return _items("goals.yaml", "goals")


def areas():
    return _items("areas.yaml", "areas")


def goal_refs():
    return {"goal://%s" % goal["slug"] for goal in goals() if goal.get("slug")}


def area_refs():
    return {"area://%s" % area["slug"] for area in areas() if area.get("slug")}


def get_goal(goal_ref):
    if not isinstance(goal_ref, str) or not goal_ref.startswith("goal://"):
        raise KeyError(goal_ref)
    slug = goal_ref[len("goal://"):]
    for goal in goals():
        if goal.get("slug") == slug:
            return goal
    raise KeyError(goal_ref)
