from dataclasses import dataclass
from typing import Any

from oc_app.modules.work_plan.api import WorkPlanAPI
from oc_app.platform.http import send_json

from .query import QueryController, query_values


_CARD_FIELDS = ("id", "title", "assignee", "status", "run_id", "lease", "depth")


def _metadata_graph(value: object) -> dict:
    """Whitelist a subgraph for the on-demand human HTTP boundary.

    The application graph also carries Card body/sections for execution
    consumers. Those fields must never ride a list or overview response.
    """
    graph = value if isinstance(value, dict) else {}
    cards = graph.get("cards") if isinstance(graph.get("cards"), list) else []
    links = graph.get("links") if isinstance(graph.get("links"), list) else []
    return {
        "board": str(graph.get("board") or ""),
        "root_id": str(graph.get("root_id") or ""),
        "cards": [
            {key: row.get(key) for key in _CARD_FIELDS if key in row}
            for row in cards if isinstance(row, dict)
        ],
        "links": [
            {"parent": str(row.get("parent") or ""), "child": str(row.get("child") or "")}
            for row in links if isinstance(row, dict)
        ],
        "truncated": graph.get("truncated") is True,
    }


@dataclass(slots=True)
class WorkPlanHttpQuery(QueryController):
    api: WorkPlanAPI

    async def try_handle(self, scope: dict, send: Any) -> bool:
        if str(scope.get("method") or "GET").upper() != "GET":
            return False
        path = str(scope.get("path") or "")
        if path not in {"/v1/work-plan/board", "/v1/work-plan/boards", "/v1/work-plan/card", "/v1/work-plan/subgraph"}:
            return False
        values = query_values(scope)
        board = values.get("board", "")
        if path.endswith("/boards"):
            boards = [item for item in values.get("boards", "").split(",") if item]
            if not boards:
                await send_json(send, 400, {"error": "boards_required"})
                return True
            try:
                limit = int(values.get("limit") or 500)
            except ValueError:
                await send_json(send, 400, {"error": "invalid_limit"})
                return True
            await self.invoke(scope, send, lambda: self.api.board_summaries(boards, limit_per_board=limit))
            return True
        if not board:
            await send_json(send, 400, {"error": "board_required"})
            return True
        try:
            limit = int(values.get("limit") or (1000 if path.endswith("/subgraph") else 500))
        except ValueError:
            await send_json(send, 400, {"error": "invalid_limit"})
            return True
        if path.endswith("/board"):
            call = lambda: self.api.board_summary(board, limit=limit)
        else:
            card_id = values.get("card_id", "")
            if not card_id:
                await send_json(send, 400, {"error": "card_id_required"})
                return True
            call = (lambda: _metadata_graph(self.api.card_subgraph(card_id, board, limit=limit))) \
                if path.endswith("/subgraph") else lambda: self.api.card_context(card_id, board)
        await self.invoke(scope, send, call)
        return True


__all__ = ["WorkPlanHttpQuery"]
