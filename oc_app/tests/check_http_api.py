"""Human HTTP routes are direct Module API adapters, not Capability proxies."""

from __future__ import annotations

import asyncio
import base64
import json
from types import SimpleNamespace

from contexture import Principal, current_principal

from oc_app.http_api.application import build_module_route_api
from oc_app.http_api.execution import ExecutionHttpQuery


class Auth:
    async def __call__(self, request):
        if request.headers.get("authorization") != "Bearer human":
            return None
        return Principal(subject="alice", claims={"projects": ["demo"]})


class API:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict]] = []

    def create_workitem(self, **arguments):
        self.calls.append(("create_workitem", arguments))
        return {"ok": True, "principal": current_principal().subject}

    def read_desk(self, **arguments):
        self.calls.append(("read_desk", arguments))
        return {"mime_type": "application/octet-stream", "data": b"\x00\xff"}

    async def list_schedules(self, **arguments):
        self.calls.append(("list_schedules", arguments))
        return {"schedules": []}


class ExecutionAPI:
    def __init__(self) -> None:
        self.arguments = None

    def work_changes(self, **arguments):
        self.arguments = arguments
        return {"board": arguments["board"], "events": []}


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
        workitem_api=api,
        workspace_api=api,
        schedule_api=api,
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

    desk = await request(app, "GET", "/v1/desk/read?path=artifact.bin&byte_budget=10")
    assert desk[0] == 200
    assert desk[1]["encoding"] == "base64"
    assert base64.b64decode(desk[1]["content"]) == b"\x00\xff"

    schedules = await request(app, "GET", "/v1/schedule/list")
    assert schedules == (200, {"schedules": []})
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


def main() -> int:
    asyncio.run(check())
    print("OC App HTTP API: direct Module calls, binding, async and Desk projection pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
