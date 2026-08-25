from dataclasses import dataclass
from typing import Any

from oc_app.modules.execution.api import ExecutionAPI
from oc_app.platform.http import send_json

from .query import QueryController, query_values


@dataclass(slots=True)
class ExecutionHttpQuery(QueryController):
    api: ExecutionAPI

    async def try_handle(self, scope: dict, send: Any) -> bool:
        if str(scope.get("method") or "GET").upper() != "GET":
            return False
        path = str(scope.get("path") or "")
        if path not in {"/v1/execution/pending", "/v1/execution/changes"}:
            return False
        values = query_values(scope)
        board = values.get("board") or None
        project = values.get("project") or None
        limit = int(values.get("limit") or (200 if path.endswith("pending") else 50))
        if path.endswith("pending"):
            selected = lambda: self.api.pending_work(
                board=board, project=project, limit=limit
            )
        else:
            if not board:
                await send_json(send, 400, {"error": "board_required"})
                return True
            since_event_id = int(values.get("since_event_id") or 0)
            kinds = [value for value in values.get("kinds", "").split(",") if value] or None
            selected = lambda: self.api.work_changes(
                board=board,
                since_event_id=since_event_id,
                limit=limit,
                kinds=kinds,
            )
        await self.invoke(scope, send, selected)
        return True


__all__ = ["ExecutionHttpQuery"]
