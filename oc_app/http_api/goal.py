import json
from dataclasses import dataclass
from typing import Any

from oc_app.modules.goal.api import GoalAPI

from .query import QueryController


@dataclass(slots=True)
class GoalHttpQuery(QueryController):
    api: GoalAPI

    async def try_handle(self, scope: dict, send: Any) -> bool:
        if str(scope.get("method") or "GET").upper() != "GET":
            return False
        call = {
            "/v1/areas": self.api.list_areas,
            "/v1/goals": self.api.list_goals,
            "/v1/focus": lambda: json.loads(self.api.current_focus()),
        }.get(str(scope.get("path") or ""))
        if call is None:
            return False
        await self.invoke(scope, send, call)
        return True


__all__ = ["GoalHttpQuery"]
