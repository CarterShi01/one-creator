"""Human HTTP routes call active Module APIs directly."""

from __future__ import annotations

import asyncio
import base64
import json
from types import SimpleNamespace

from contexture import Principal, current_principal

from oc_app.http_api.application import build_module_route_api
from oc_app.http_api.work import WorkHttpQuery


class Auth:
    async def __call__(self, request):
        if request.headers.get("authorization") != "Bearer human":
            return None
        return Principal(subject="alice", claims={"projects": ["demo"]})


class API:
    def __init__(self) -> None:
        self.calls = []

    def create_task(self, **arguments):
        self.calls.append(("create_task", arguments))
        return {"ok": True, "principal": current_principal().subject,
                "task": {"id": "41", "title": arguments["title"]}}

    def move_task(self, **arguments):
        self.calls.append(("move_task", arguments))
        return {"ok": True, "task": {"id": arguments["task_id"],
                                       "status": arguments["status"]}}

    def read_desk(self, **arguments):
        return {"mime_type": "application/octet-stream", "data": b"\x00\xff"}

    def list_receipts(self, limit: int = 200):
        return {"records": [], "limit": limit}

    def storage_health(self, **arguments):
        return {"available": False}

    def catalog(self, **arguments):
        return {"available": True, "buckets": {}}

    async def list_schedules(self, **arguments):
        return {"schedules": []}


class WorkQueryAPI:
    def list_tasks(self, project, *, include_archived=False, limit=500):
        return {"project": project, "board": f"{project}/_work", "count": 1,
                "tasks": [{"id": "41", "title": "Direct", "status": "ready"}],
                "truncated": False}

    def get_task(self, project, task_id):
        return {"project": project, "id": task_id, "title": "Direct", "status": "ready"}

    def ready_tasks(self, project, *, limit=200):
        return self.list_tasks(project, limit=limit)

    def task_graph(self, project, *, task_id=None, limit=1000):
        return {"project": project, "board": f"{project}/_work", "root_id": task_id or "",
                "cards": [], "links": [], "truncated": False}


async def request(app, method, target, *, token="human", body=None):
    path, _, query = target.partition("?")
    messages = iter([{"type": "http.request", "body": json.dumps(body or {}).encode(),
                      "more_body": False}])
    sent = []
    await app.try_handle(
        {"type": "http", "method": method, "path": path,
         "query_string": query.encode(),
         "headers": [(b"authorization", f"Bearer {token}".encode())]},
        lambda: asyncio.sleep(0, result=next(messages)),
        lambda message: asyncio.sleep(0, result=sent.append(message)),
    )
    return sent[0]["status"], json.loads(sent[1]["body"])


async def check() -> None:
    api = API()
    channels = SimpleNamespace(
        work_api=api, workspace_api=api, schedule_api=api, audit_api=api,
        infrastructure_api=api, operations_api=api,
    )
    app = build_module_route_api(channels, Auth())
    created = await request(app, "POST", "/v1/work/tasks", body={
        "project": "demo", "title": "Direct Task", "execution_mode": "manual",
    })
    assert created[0] == 201 and created[1]["principal"] == "alice"
    assert api.calls[-1] == ("create_task", {
        "project": "demo", "title": "Direct Task", "execution_mode": "manual",
    })
    moved = await request(app, "POST", "/v1/work/tasks/move", body={
        "project": "demo", "task_id": "41", "status": "running",
    })
    assert moved == (200, {"ok": True, "task": {"id": "41", "status": "running"}})

    desk = await request(app, "GET", "/v1/desk/read?path=artifact.bin&byte_budget=10")
    assert desk[0] == 200 and base64.b64decode(desk[1]["content"]) == b"\x00\xff"
    assert await request(app, "GET", "/v1/schedule/list") == (200, {"schedules": []})
    assert (await request(app, "GET", "/v1/receipts?limit=25"))[1]["limit"] == 25
    assert await request(app, "GET", "/v1/storage/health") == (200, {"available": False})
    assert (await request(app, "GET", "/v1/operations/catalog"))[1]["available"] is True
    assert await request(app, "GET", "/v1/schedule/list", token="bad") == (
        401, {"error": "unauthorized"},
    )

    controller = WorkHttpQuery(Auth(), WorkQueryAPI())
    sent = []
    scope = {"type": "http", "method": "GET", "path": "/v1/work/tasks",
             "query_string": b"project=demo&limit=25",
             "headers": [(b"authorization", b"Bearer human")]}
    assert await controller.try_handle(
        scope, lambda message: asyncio.sleep(0, result=sent.append(message))
    )
    page = json.loads(sent[1]["body"])
    assert sent[0]["status"] == 200 and page["board"] == "demo/_work"


def main() -> int:
    asyncio.run(check())
    print("OC App HTTP API: Task, supporting reads and authentication pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
