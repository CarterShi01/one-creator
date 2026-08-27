"""Activity REST accepts only its workload credential and binds machine identity."""

from __future__ import annotations

import asyncio
import json

from contexture import Principal

from oc_app.machine_api.activity import ActivityHttpApplication


class Runtime:
    def __init__(self) -> None:
        self.writes: list[tuple[str, dict]] = []

    def beat(self, node_id, **changes):
        self.writes.append(("beat", {"node_id": node_id, **changes}))
        return {"ok": True}

    def scan(self, machine, sightings, machine_ref=None):
        self.writes.append(("scan", {"machine": machine, "sightings": sightings,
                                     "machine_ref": machine_ref}))
        return {"ok": True}


class Auth:
    async def __call__(self, request):
        token = request.headers.get("authorization", "").removeprefix("Bearer ")
        if token == "activity":
            return Principal(subject="alice", scopes={"activity:write"}, claims={
                "credential_kind": "activity", "hand": "laptop-activity",
            })
        if token == "hand":
            return Principal(subject="alice", scopes={"oc:mcp"}, claims={
                "credential_kind": "hand", "hand": "laptop-cc",
            })
        return None


async def request(app, path, body, token="activity"):
    sent = []
    messages = iter([{"type": "http.request", "body": json.dumps(body).encode(),
                      "more_body": False}])
    scope = {"type": "http", "method": "POST", "path": path,
             "headers": [(b"authorization", f"Bearer {token}".encode())]}
    await app(scope, lambda: asyncio.sleep(0, result=next(messages)),
              lambda message: asyncio.sleep(0, result=sent.append(message)))
    return sent[0]["status"], json.loads(sent[1]["body"])


async def check() -> None:
    runtime = Runtime()
    app = ActivityHttpApplication(Auth(), runtime)  # type: ignore[arg-type]
    beat = await request(app, "/v1/activity/beat", {
        "node_id": "laptop:claude-code:one", "kind": "interactive",
        "machine_ref": "machine://laptop", "capacity": 0, "active": 0,
    })
    assert beat[0] == 200 and len(runtime.writes) == 1
    scan = await request(app, "/v1/activity/scan", {
        "machine": "laptop", "machine_ref": "machine://laptop", "sightings": [],
    })
    assert scan[0] == 200 and len(runtime.writes) == 2
    spoof_node = await request(app, "/v1/activity/beat", {
        "node_id": "other:claude-code", "machine_ref": "machine://laptop",
    })
    assert spoof_node[0] == 403 and len(runtime.writes) == 2
    spoof_machine = await request(app, "/v1/activity/scan", {
        "machine": "other", "sightings": [],
    })
    assert spoof_machine[0] == 403 and len(runtime.writes) == 2
    wrong_workload = await request(app, "/v1/activity/beat", {
        "node_id": "laptop:claude-code",
    }, token="hand")
    assert wrong_workload[0] == 403 and len(runtime.writes) == 2


if __name__ == "__main__":
    asyncio.run(check())
    print("OC App Activity REST: workload and machine identity gates pass")
