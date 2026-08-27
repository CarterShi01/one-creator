from dataclasses import dataclass
from typing import Any

from oc_app.modules.workitem.api import WorkItemAPI

from .query import QueryController, query_values


@dataclass(slots=True)
class WorkItemHttpQuery(QueryController):
    api: WorkItemAPI

    async def try_handle(self, scope: dict, send: Any) -> bool:
        if str(scope.get("method") or "GET").upper() != "GET" or scope.get("path") not in {"/v1/workitems", "/v1/workitem"}:
            return False
        values = query_values(scope)
        if scope.get("path") == "/v1/workitem":
            workitem_id = values.get("id") or ""
            if not workitem_id:
                await send_json(send, 400, {"error": "id_required"})
                return True
            await self.invoke(scope, send, lambda: self.api.find_workitem(workitem_id))
        else:
            project = values.get("project") or None
            await self.invoke(scope, send, lambda: self.api.list_workitems(project))
        return True


__all__ = ["WorkItemHttpQuery"]
