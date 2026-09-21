"""Read-only Goal tools."""

from __future__ import annotations

from contexture import Tool

from oc_app.capabilities.access import services
from oc_app.modules.goal.api import Slug


def _api(tool: Tool):
    return services(tool).goal_api


class ListAreas(Tool):
    def __init__(self) -> None:
        super().__init__(name="list-areas", description="List attention areas, their budgets, and standards.", read_only=True)

    async def invoke(self) -> dict:
        return _api(self).list_areas()


class ListGoals(Tool):
    def __init__(self) -> None:
        super().__init__(name="list-goals", description="List goals grouped by area with horizons and criteria.", read_only=True)

    async def invoke(self) -> dict:
        return _api(self).list_goals()


class GetArea(Tool):
    def __init__(self) -> None:
        super().__init__(name="get-area", description="Return one attention area by slug.", read_only=True)

    async def invoke(self, slug: Slug) -> dict:
        return _api(self).get_area(slug)


class GetGoal(Tool):
    def __init__(self) -> None:
        super().__init__(name="get-goal", description="Return one goal by slug.", read_only=True)

    async def invoke(self, slug: Slug) -> dict:
        return _api(self).get_goal(slug)


class ReadCurrentFocus(Tool):
    def __init__(self) -> None:
        super().__init__(name="current-focus", description="Read the current main thread and not-doing list.", read_only=True)

    async def invoke(self) -> str:
        return _api(self).current_focus()


class DescribeGoalObjects(Tool):
    def __init__(self) -> None:
        super().__init__(name="object-shapes", description="Read validated shapes of Area, Goal, and Focus.", read_only=True)

    async def invoke(self) -> str:
        return _api(self).object_shapes()
