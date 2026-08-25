from dataclasses import dataclass
from typing import Any

from oc_app.modules.work_plan.api import WorkPlanAPI
from oc_app.platform.http import send_json

from .query import QueryController, query_values


@dataclass(slots=True)
class WorkPlanHttpQuery(QueryController):
    api: WorkPlanAPI

    async def try_handle(self, scope: dict, send: Any) -> bool:
        if str(scope.get("method") or "GET").upper() != "GET":
            return False
        path = str(scope.get("path") or "")
        if path not in {"/v1/work-plan/board", "/v1/work-plan/card"}:
            return False
        values = query_values(scope)
        board = values.get("board", "")
        if not board:
            await send_json(send, 400, {"error": "board_required"})
            return True
        if path.endswith("/board"):
            limit = int(values.get("limit") or 500)
            call = lambda: self.api.board_summary(board, limit=limit)
        else:
            card_id = values.get("card_id", "")
            if not card_id:
                await send_json(send, 400, {"error": "card_id_required"})
                return True
            call = lambda: self.api.card_context(card_id, board)
        await self.invoke(scope, send, call)
        return True


__all__ = ["WorkPlanHttpQuery"]
