"""Read-only Goal tools."""

from __future__ import annotations

from contexture import Tool

from ...models.entities import Slug
from ...use_cases import queries


def _repository(tool: Tool):
    return tool.channels.goal_repository


class ListAreas(Tool):
    def __init__(self) -> None:
        super().__init__(name="list-areas", description="List attention areas, their budgets, and standards.", read_only=True)

    async def invoke(self) -> dict:
        return queries.list_areas(_repository(self))


class ListGoals(Tool):
    def __init__(self) -> None:
        super().__init__(name="list-goals", description="List goals grouped by area with horizons and criteria.", read_only=True)

    async def invoke(self) -> dict:
        return queries.list_goals(_repository(self))


class GetArea(Tool):
    def __init__(self) -> None:
        super().__init__(name="get-area", description="Return one attention area by slug.", read_only=True)

    async def invoke(self, slug: Slug) -> dict:
        return queries.get_area(_repository(self), slug)


class GetGoal(Tool):
    def __init__(self) -> None:
        super().__init__(name="get-goal", description="Return one goal by slug.", read_only=True)

    async def invoke(self, slug: Slug) -> dict:
        return queries.get_goal(_repository(self), slug)


class ReadCurrentFocus(Tool):
    def __init__(self) -> None:
        super().__init__(name="current-focus", description="Read the current main thread and not-doing list.", read_only=True)

    async def invoke(self) -> str:
        return queries.current_focus(_repository(self))


class DescribeGoalObjects(Tool):
    def __init__(self) -> None:
        super().__init__(name="object-shapes", description="Read validated shapes of Area, Goal, and Focus.", read_only=True)

    async def invoke(self) -> str:
        return queries.object_shapes()
