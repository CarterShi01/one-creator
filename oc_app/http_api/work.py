"""Read-only HTTP projection for Tasks and their dependency DAG.

``project`` is optional everywhere: a slug filters to one Project, ``none`` to
Tasks without a Project, and no value to every Task the caller can see.  With
``task_id`` it must name the Task's own Project when given.
"""

from dataclasses import dataclass
from typing import Any

from oc_app.modules.work.api import WorkAPI
from oc_app.platform.http import send_json

from .query import QueryController, query_values


@dataclass(slots=True)
class WorkHttpQuery(QueryController):
    api: WorkAPI

    async def try_handle(self, scope: dict, send: Any) -> bool:
        if str(scope.get("method") or "GET").upper() != "GET":
            return False
        path = str(scope.get("path") or "")
        if path not in {
            "/v1/work/tasks", "/v1/work/task", "/v1/work/ready", "/v1/work/graph",
            "/v1/work/context", "/v1/work/board", "/v1/work/dag",
            "/v1/work/records",
        }:
            return False
        values = query_values(scope)
        project = values.get("project") or None
        try:
            default_limit = 1000 if path.endswith("graph") else 100 if path.endswith("dag") else 20 if path.endswith("board") else 30 if path.endswith("records") else 500
            limit = int(values.get("limit") or default_limit)
        except ValueError:
            await send_json(send, 400, {"error": "invalid_limit"})
            return True
        task_id = values.get("task_id", "")
        if not task_id and path in {"/v1/work/task", "/v1/work/context", "/v1/work/dag"}:
            await send_json(send, 400, {"error": "task_id_required"})
            return True
        if path.endswith("/records"):
            call = lambda: self.api.task_records(
                project=project, query=values.get("query", ""),
                cursor=values.get("cursor") or None, limit=limit,
            )
        elif path.endswith("/board"):
            call = lambda: self.api.task_board(
                project=project, status=values.get("status", ""),
                query=values.get("query", ""),
                cursor=values.get("cursor") or None, limit=limit,
                level=values.get("level", "root"),
            )
        elif path.endswith("/dag"):
            call = lambda: self.api.task_dag(task_id, project=project, limit=min(limit, 100))
        elif path.endswith("/context"):
            call = lambda: self.api.context_view(task_id, project=project, byte_budget=limit)
        elif path.endswith("/tasks"):
            include_archived = values.get("include_archived", "false").lower() in {"true", "1"}
            call = lambda: self.api.list_tasks(
                project=project, include_archived=include_archived, limit=limit,
            )
        elif path.endswith("/task"):
            call = lambda: self.api.get_task(task_id, project=project)
        elif path.endswith("/ready"):
            call = lambda: self.api.ready_tasks(project=project, limit=limit)
        else:
            call = lambda: self.api.task_graph(
                project=project, task_id=task_id or None, limit=limit,
            )
        await self.invoke(scope, send, call)
        return True


__all__ = ["WorkHttpQuery"]
