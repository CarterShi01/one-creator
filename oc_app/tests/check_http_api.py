"""Human HTTP routes are direct Module API adapters, not Capability proxies."""

from __future__ import annotations

import asyncio
import base64
import json
from types import SimpleNamespace

from contexture import Principal, current_principal

from oc_app.http_api.application import build_module_route_api
from oc_app.http_api.execution import ExecutionHttpQuery
from oc_app.http_api.work_plan import WorkPlanHttpQuery
from oc_app.http_api.work import WorkHttpQuery


class Auth:
    async def __call__(self, request):
        if request.headers.get("authorization") != "Bearer human":
            return None
        return Principal(subject="alice", claims={"projects": ["demo"]})


class SimulatedConflictError(RuntimeError):
    """Name intentionally matches the repository's stable CAS error suffix."""


class API:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict]] = []

    def create_workitem(self, **arguments):
        self.calls.append(("create_workitem", arguments))
        return {"ok": True, "principal": current_principal().subject}

    def update_workitem(self, **arguments):
        self.calls.append(("update_workitem", arguments))
        if arguments.get("title") == "Forbidden":
            raise PermissionError("another owner's WorkItem is read-only")
        if arguments.get("title") == "Stale":
            raise SimulatedConflictError("expected revision 2, found 3")
        return {"ok": True, "ref": arguments["workitem_ref"], "revision": 3}

    def accept_workitem(self, **arguments):
        self.calls.append(("accept_workitem", arguments))
        if arguments.get("artifact_index_ref") == "bad":
            raise ValueError("Artifact Index does not belong to this WorkItem")
        return {"ok": True, "ref": arguments["workitem_ref"], "state": "accepted", "revision": 4}

    def cancel_workitem(self, **arguments):
        self.calls.append(("cancel_workitem", arguments))
        return {"ok": True, "ref": arguments["workitem_ref"], "state": "canceled", "revision": 4}

    def acknowledge_ledger(self, **arguments):
        self.calls.append(("acknowledge_ledger", arguments))
        return {"ok": True, "ref": arguments["workitem_ref"], "revision": 4}

    def request_revision(self, **arguments):
        self.calls.append(("request_revision", arguments))
        return {"ok": True, "ref": arguments["workitem_ref"], "revision": 4}

    def read_desk(self, **arguments):
        self.calls.append(("read_desk", arguments))
        return {"mime_type": "application/octet-stream", "data": b"\x00\xff"}

    def list_receipts(self, limit: int = 200):
        self.calls.append(("list_receipts", {"limit": limit}))
        return {"records": []}

    def storage_health(self, **arguments):
        self.calls.append(("storage_health", arguments))
        return {"available": False}

    def catalog(self, **arguments):
        self.calls.append(("catalog", arguments))
        return {"available": True, "buckets": {}}

    async def list_schedules(self, **arguments):
        self.calls.append(("list_schedules", arguments))
        return {"schedules": []}

    def create_task(self, **arguments):
        self.calls.append(("create_task", arguments))
        return {"ok": True, "task": {"id": "41", "title": arguments["title"]}}

    def move_task(self, **arguments):
        self.calls.append(("move_task", arguments))
        return {"ok": True, "task": {"id": arguments["task_id"], "status": arguments["status"]}}


class ExecutionAPI:
    def __init__(self) -> None:
        self.arguments = None

    def work_changes(self, **arguments):
        self.arguments = arguments
        return {"board": arguments["board"], "events": []}


class WorkPlanAPI:
    def card_subgraph(self, card_id, board, limit=1000):
        return {
            "board": board, "root_id": card_id, "truncated": False, "links": [],
            "cards": [{"id": card_id, "title": "Root", "status": "done", "depth": 0,
                       "body": "must not leave", "sections": {"DESCRIPTION": "secret"}}],
        }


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


async def request(app, method: str, target: str, *, token="human", body=None):
    path, _, query = target.partition("?")
    raw = json.dumps(body or {}).encode() if body is not None else b""
    messages = iter([{"type": "http.request", "body": raw, "more_body": False}])
    sent = []
    await app.try_handle(
        {
            "type": "http",
            "method": method,
            "path": path,
            "query_string": query.encode(),
            "headers": [(b"authorization", f"Bearer {token}".encode())],
        },
        lambda: asyncio.sleep(0, result=next(messages)),
        lambda message: asyncio.sleep(0, result=sent.append(message)),
    )
    return sent[0]["status"], json.loads(sent[1]["body"])


async def check() -> None:
    api = API()
    channels = SimpleNamespace(
        work_api=api,
        workitem_api=api,
        workspace_api=api,
        schedule_api=api,
        audit_api=api,
        infrastructure_api=api,
        operations_api=api,
    )
    app = build_module_route_api(channels, Auth())  # type: ignore[arg-type]
    created = await request(
        app,
        "POST",
        "/v1/workitems",
        body={"project_ref": "project://demo", "title": "Direct"},
    )
    assert created == (201, {"ok": True, "principal": "alice"})
    assert api.calls[-1] == (
        "create_workitem",
        {"project_ref": "project://demo", "title": "Direct"},
    )

    task_created = await request(app, "POST", "/v1/work/tasks", body={
        "project": "demo", "title": "Direct Task", "execution_mode": "manual",
    })
    assert task_created == (201, {"ok": True, "task": {"id": "41", "title": "Direct Task"}})
    assert api.calls[-1] == ("create_task", {
        "project": "demo", "title": "Direct Task", "execution_mode": "manual",
    })
    task_moved = await request(app, "POST", "/v1/work/tasks/move", body={
        "project": "demo", "task_id": "41", "status": "running",
    })
    assert task_moved[0] == 200 and task_moved[1]["task"]["status"] == "running"

    ref = "workitem://demo/wi_123"
    updated = await request(app, "POST", "/v1/workitems/update", body={
        "workitem_ref": ref, "expected_revision": 2, "title": "Reframed",
    })
    assert updated == (200, {"ok": True, "ref": ref, "revision": 3})
    assert api.calls[-1] == ("update_workitem", {
        "workitem_ref": ref, "expected_revision": 2, "title": "Reframed",
    })
    accepted = await request(app, "POST", "/v1/workitems/accept", body={
        "workitem_ref": ref, "expected_revision": 3,
        "artifact_index_ref": "work://demo/wi_123-title/artifact-index.yaml",
    })
    assert accepted[0] == 200 and accepted[1]["state"] == "accepted"
    canceled = await request(app, "POST", "/v1/workitems/cancel", body={
        "workitem_ref": ref, "expected_revision": 3,
    })
    assert canceled[0] == 200 and canceled[1]["state"] == "canceled"
    acknowledged = await request(app, "POST", "/v1/workitems/ledger/acknowledge", body={
        "workitem_ref": ref, "expected_revision": 3, "indexes": [0],
    })
    assert acknowledged == (200, {"ok": True, "ref": ref, "revision": 4})
    revision_requested = await request(app, "POST", "/v1/workitems/request-revision", body={
        "workitem_ref": ref, "expected_revision": 3, "feedback": "Attach mobile evidence",
    })
    assert revision_requested == (200, {"ok": True, "ref": ref, "revision": 4})
    assert api.calls[-1] == ("request_revision", {
        "workitem_ref": ref, "expected_revision": 3, "feedback": "Attach mobile evidence",
    })

    # Direct HTTP calls must preserve the three recoverable failure classes.
    # The browser disables impossible actions, but the authority boundary
    # cannot rely on a button being disabled.
    forbidden = await request(app, "POST", "/v1/workitems/update", body={
        "workitem_ref": ref, "expected_revision": 2, "title": "Forbidden",
    })
    assert forbidden == (403, {
        "error": "forbidden", "detail": "another owner's WorkItem is read-only",
    })
    stale = await request(app, "POST", "/v1/workitems/update", body={
        "workitem_ref": ref, "expected_revision": 2, "title": "Stale",
    })
    assert stale == (409, {
        "error": "revision_conflict", "detail": "expected revision 2, found 3",
    })
    rejected = await request(app, "POST", "/v1/workitems/accept", body={
        "workitem_ref": ref, "expected_revision": 3, "artifact_index_ref": "bad",
    })
    assert rejected == (422, {"error": "Artifact Index does not belong to this WorkItem"})

    desk = await request(app, "GET", "/v1/desk/read?path=artifact.bin&byte_budget=10")
    assert desk[0] == 200
    assert desk[1]["encoding"] == "base64"
    assert base64.b64decode(desk[1]["content"]) == b"\x00\xff"

    schedules = await request(app, "GET", "/v1/schedule/list")
    assert schedules == (200, {"schedules": []})
    receipts = await request(app, "GET", "/v1/receipts?limit=25")
    assert receipts == (200, {"records": []})
    assert api.calls[-1] == ("list_receipts", {"limit": 25})
    storage = await request(app, "GET", "/v1/storage/health")
    assert storage == (200, {"available": False})
    operations = await request(app, "GET", "/v1/operations/catalog")
    assert operations == (200, {"available": True, "buckets": {}})
    unauthorized = await request(app, "GET", "/v1/schedule/list", token="bad")
    assert unauthorized == (401, {"error": "unauthorized"})

    execution = ExecutionAPI()
    controller = ExecutionHttpQuery(Auth(), execution)  # type: ignore[arg-type]
    sent = []
    scope = {
        "type": "http",
        "method": "GET",
        "path": "/v1/execution/changes",
        "query_string": b"board=demo%2Funit&limit=25&since_event_id=7&kinds=done%2Cblocked",
        "headers": [(b"authorization", b"Bearer human")],
    }
    assert await controller.try_handle(
        scope, lambda message: asyncio.sleep(0, result=sent.append(message))
    )
    assert sent[0]["status"] == 200
    assert execution.arguments == {
        "board": "demo/unit",
        "since_event_id": 7,
        "limit": 25,
        "kinds": ["done", "blocked"],
    }

    graph_controller = WorkPlanHttpQuery(Auth(), WorkPlanAPI())  # type: ignore[arg-type]
    graph_sent = []
    graph_scope = {
        "type": "http", "method": "GET", "path": "/v1/work-plan/subgraph",
        "query_string": b"board=demo%2Funit&card_id=root&limit=25",
        "headers": [(b"authorization", b"Bearer human")],
    }
    assert await graph_controller.try_handle(
        graph_scope, lambda message: asyncio.sleep(0, result=graph_sent.append(message))
    )
    assert graph_sent[0]["status"] == 200
    graph = json.loads(graph_sent[1]["body"])
    assert graph["root_id"] == "root"
    assert graph["cards"] == [{"id": "root", "title": "Root", "status": "done", "depth": 0}]
    assert "body" not in graph["cards"][0] and "sections" not in graph["cards"][0]

    work_controller = WorkHttpQuery(Auth(), WorkQueryAPI())  # type: ignore[arg-type]
    task_sent = []
    task_scope = {
        "type": "http", "method": "GET", "path": "/v1/work/tasks",
        "query_string": b"project=demo&limit=25",
        "headers": [(b"authorization", b"Bearer human")],
    }
    assert await work_controller.try_handle(
        task_scope, lambda message: asyncio.sleep(0, result=task_sent.append(message))
    )
    assert task_sent[0]["status"] == 200
    task_page = json.loads(task_sent[1]["body"])
    assert task_page["board"] == "demo/_work"
    assert task_page["tasks"][0]["status"] == "ready"


def main() -> int:
    asyncio.run(check())
    print("OC App HTTP API: direct Module calls, binding, async and Desk projection pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
