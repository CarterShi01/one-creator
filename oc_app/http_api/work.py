"""Read-only HTTP projection for Project Tasks and their dependency DAG."""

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
        project = values.get("project", "")
        if not project and not path.endswith("/board"):
            await send_json(send, 400, {"error": "project_required"})
            return True
        try:
            default_limit = 1000 if path.endswith("graph") else 100 if path.endswith("dag") else 20 if path.endswith("board") else 30 if path.endswith("records") else 500
            limit = int(values.get("limit") or default_limit)
        except ValueError:
            await send_json(send, 400, {"error": "invalid_limit"})
            return True
        if path.endswith("/records"):
            call = lambda: self.api.task_records(
                project, query=values.get("query", ""),
                cursor=values.get("cursor") or None, limit=limit,
            )
        elif path.endswith("/board"):
            status = values.get("status", "")
            call = lambda: self.api.task_board(
                project=project or None, status=status, query=values.get("query", ""),
                cursor=values.get("cursor") or None, limit=limit,
                level=values.get("level", "root"),
            )
        elif path.endswith("/dag"):
            task_id = values.get("task_id", "")
            if not task_id:
                await send_json(send, 400, {"error": "task_id_required"})
                return True
            call = lambda: self.api.task_dag(project, task_id, limit=min(limit, 100))
        elif path.endswith("/context"):
            task_id = values.get("task_id", "")
            if not task_id:
                await send_json(send, 400, {"error": "task_id_required"})
                return True
            call = lambda: self.api.context_view(project, task_id, byte_budget=limit)
        elif path.endswith("/tasks"):
            include_archived = values.get("include_archived", "false").lower() in {"true", "1"}
            call = lambda: self.api.list_tasks(
                project, include_archived=include_archived, limit=limit
            )
        elif path.endswith("/task"):
            task_id = values.get("task_id", "")
            if not task_id:
                await send_json(send, 400, {"error": "task_id_required"})
                return True
            call = lambda: self.api.get_task(project, task_id)
        elif path.endswith("/ready"):
            call = lambda: self.api.ready_tasks(project, limit=limit)
        else:
            task_id = values.get("task_id") or None
            call = lambda: self.api.task_graph(project, task_id=task_id, limit=limit)
        await self.invoke(scope, send, call)
        return True


__all__ = ["WorkHttpQuery"]
