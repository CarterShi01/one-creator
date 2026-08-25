from dataclasses import dataclass
from typing import Any

from oc_app.modules.workitem.api import WorkItemAPI

from .query import QueryController, query_values


@dataclass(slots=True)
class WorkItemHttpQuery(QueryController):
    api: WorkItemAPI

    async def try_handle(self, scope: dict, send: Any) -> bool:
        if str(scope.get("method") or "GET").upper() != "GET" or scope.get("path") != "/v1/workitems":
            return False
        project = query_values(scope).get("project") or None
        await self.invoke(scope, send, lambda: self.api.list_workitems(project))
        return True


__all__ = ["WorkItemHttpQuery"]
