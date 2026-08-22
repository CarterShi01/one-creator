"""Read-side Goal use cases."""

from __future__ import annotations

import json

from ..models.entities import Area, Focus, Goal
from ..models.repository import GoalRepository


def dump(value: Area | Goal | Focus) -> dict:
    return value.model_dump(mode="json")


def list_areas(repository: GoalRepository) -> dict:
    areas = repository.sorted_areas()
    return {"count": len(areas), "active_budget_sum": sum(item.budget for item in areas if item.status == "active"),
            "areas": [dump(item) for item in areas]}


def list_goals(repository: GoalRepository) -> dict:
    goals = repository.sorted_goals()
    return {"count": len(goals), "goals": [dump(item) for item in goals]}


def get_area(repository: GoalRepository, slug: str) -> dict:
    return dump(repository.area(slug))


def get_goal(repository: GoalRepository, slug: str) -> dict:
    return dump(repository.goal(slug))


def current_focus(repository: GoalRepository) -> str:
    return json.dumps(dump(repository.focus()), ensure_ascii=False, indent=2)


def object_shapes() -> str:
    shapes = {"Area": Area.model_json_schema(), "Goal": Goal.model_json_schema(), "Focus": Focus.model_json_schema()}
    return json.dumps(shapes, ensure_ascii=False, indent=2)
