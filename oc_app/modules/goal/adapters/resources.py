"""Goal Resource presentation backed by the Goal repository.

The resource boundary deliberately receives its egress projectors.  Which
fields a particular Brain principal may see is a host security concern; this
adapter owns URI dispatch and obtains the declarations through the new domain
repository, but does not import Brain to make that policy decision.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ..application.ports import GoalRepository, NotFoundError
from ..application.queries import current_focus, get_area, get_goal, list_areas, list_goals


RecordProjector = Callable[[dict[str, Any]], dict[str, Any]]


class GoalResources:
    """Present the migrated declaration reads under their stable URI meanings."""

    def __init__(self, repository: GoalRepository, *, area_record: RecordProjector,
                 goal_record: RecordProjector) -> None:
        self._repository = repository
        self._area_record = area_record
        self._goal_record = goal_record

    def areas(self) -> dict[str, Any]:
        raw = list_areas(self._repository)
        records = [self._area_record(row) for row in raw["areas"]]
        return {"count": len(records),
                "active_budget_sum": sum(row.get("budget") or 0 for row in records
                                         if row.get("status") == "active"),
                "areas": records}

    def goals(self) -> dict[str, Any]:
        raw = list_goals(self._repository)
        records = [self._goal_record(row) for row in raw["goals"]]
        return {"count": len(records), "goals": records}

    def area(self, slug: str) -> dict[str, Any]:
        try:
            return self._area_record(get_area(self._repository, slug))
        except NotFoundError as error:
            raise KeyError(f"area://{slug}") from error

    def goal(self, slug: str) -> dict[str, Any]:
        try:
            return self._goal_record(get_goal(self._repository, slug))
        except NotFoundError as error:
            raise KeyError(f"goal://{slug}") from error

    def focus(self) -> dict[str, Any]:
        # ``current_focus`` is intentionally a serialized host read; decode it
        # once here so the Resource contract remains a JSON object as before.
        # Revision and ownership are internal concurrency fields, not part of
        # the stable founder focus declaration Resource.
        import json
        raw = json.loads(current_focus(self._repository))
        return {name: raw.get(name) for name in ("main_thread", "not_doing", "week_top")}


__all__ = ["GoalResources"]
