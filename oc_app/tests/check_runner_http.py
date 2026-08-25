"""Runner REST adapter enforces machine identity and durable replay fencing."""

from __future__ import annotations

import asyncio
import json
import tempfile
from datetime import datetime, timedelta, timezone

from contexture import Principal
from storage.activation import OBJECT_DB_SCOPE, activate_scope
from storage.api import StorageCatalog

from oc_app.machine_api.runner import RunnerHttpApplication
from oc_app.platform.persistence.object_db import connect


class Runtime:
    def __init__(self) -> None: self.writes = 0; self.reads = 0
    def _write(self, ref, arguments):
        self.writes += 1
        return {"ok": True, "ref": ref, "arguments": arguments}
    def beat(self, node_id, **changes):
        return self._write("activity/activity-beat", {"node_id": node_id, **changes})
    def next_work(self, **arguments):
        return self._write("work-execution/next-work", arguments)
    def block_card(self, **arguments):
        return self._write("work-execution/block-card", arguments)
    def complete_card(self, **arguments):
        return self._write("work-execution/complete-card", arguments)
    def card_context(self, card_id, board):
        self.reads += 1
        return {"ok": True, "ref": "work-execution/card-context",
                "arguments": {"card_id": card_id, "board": board}}


class Auth:
    async def __call__(self, request):
        token = request.headers.get("authorization", "").removeprefix("Bearer ")
        if token == "runner":
            return Principal(subject="alice", scopes=frozenset({"runner:claim", "runner:write"}),
                             claims={"credential_kind": "runner", "projects": ("demo",),
                                     "hand": "r"})
        if token == "browser":
            return Principal(subject="alice", claims={"credential_kind": "account_session"})
        return None


async def request(app, method, path, *, token="runner", body=None, key=""):
    sent = []
    raw = json.dumps(body or {}).encode() if body is not None else b""
    messages = iter([{"type": "http.request", "body": raw, "more_body": False}])
    headers = [(b"authorization", f"Bearer {token}".encode())]
    if key: headers.append((b"idempotency-key", key.encode()))
    query = b""
    if "?" in path: path, query = path.split("?", 1)[0], path.split("?", 1)[1].encode()
    await app({"type": "http", "method": method, "path": path, "query_string": query,
               "headers": headers}, lambda: asyncio.sleep(0, result=next(messages)),
              lambda message: asyncio.sleep(0, result=sent.append(message)))
    status = sent[0]["status"]
    return status, json.loads(sent[1]["body"])


async def check() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        catalog = StorageCatalog(storage_root=temporary)
        activate_scope(OBJECT_DB_SCOPE, mode="fresh", source_digest="runner-http-test", value=catalog)
        import os
        previous = os.environ.get("OC_STORAGE_ROOT"); os.environ["OC_STORAGE_ROOT"] = temporary
        try:
            runtime = Runtime()
            app = RunnerHttpApplication(Auth(), runtime, runtime, runtime)  # type: ignore[arg-type]
            payload = {"project": "demo", "automated": True, "runner_id": "r#prefect:1"}
            first = await request(app, "POST", "/v1/runner/claims", body=payload, key="claim-1")
            replay = await request(app, "POST", "/v1/runner/claims", body=payload, key="claim-1")
            assert first == replay and runtime.writes == 1
            mismatch = await request(app, "POST", "/v1/runner/claims",
                                     body={**payload, "automated": False}, key="claim-1")
            assert mismatch[0] == 422
            wrong_project = await request(app, "POST", "/v1/runner/claims",
                                          body={**payload, "project": "other"}, key="claim-other")
            assert wrong_project[0] == 403 and runtime.writes == 1
            wrong_identity = await request(app, "POST", "/v1/runner/claims",
                                           body={**payload, "runner_id": "other#prefect:1"},
                                           key="claim-other-id")
            assert wrong_identity[0] == 403 and runtime.writes == 1
            pending = await request(app, "POST", "/v1/runner/claims", body=payload, key="pending")
            assert pending[0] == 200
            with connect() as connection:
                connection.execute(
                    "UPDATE runner_http_request SET state='pending',response=NULL,updated_at=? "
                    "WHERE owner_ref=? AND request_id='pending'",
                    ((datetime.now(timezone.utc) - timedelta(minutes=6)).isoformat(), "principal://alice"),
                )
            recovered = await request(app, "POST", "/v1/runner/claims", body=payload, key="pending")
            assert recovered[0] == 200 and runtime.writes == 3
            heartbeat = {"node_id": "r", "kind": "interactive", "driver": "hermes-acp",
                         "executor": "hermes", "hand_ref": "hand://hermes-core",
                         "projects": ["demo"], "capacity": 1, "active": 0,
                         "health": "ok"}
            beat_one = await request(app, "POST", "/v1/runner/heartbeat", body=heartbeat)
            beat_two = await request(app, "POST", "/v1/runner/heartbeat", body=heartbeat)
            assert beat_one[0] == beat_two[0] == 200 and runtime.writes == 5
            assert beat_two[1]["arguments"]["kind"] == "runner"
            assert beat_two[1]["arguments"]["projects"] == ["demo"]
            spoof = await request(app, "POST", "/v1/runner/heartbeat",
                                  body={**heartbeat, "node_id": "other"})
            assert spoof[0] == 403 and runtime.writes == 5
            forbidden = await request(app, "POST", "/v1/runner/claims", token="browser",
                                      body=payload, key="claim-2")
            assert forbidden[0] == 403
            context = await request(app, "GET", "/v1/runner/context?card_id=1&board=demo%2Funit")
            assert context[0] == 200 and runtime.reads == 1
        finally:
            if previous is None: os.environ.pop("OC_STORAGE_ROOT", None)
            else: os.environ["OC_STORAGE_ROOT"] = previous


if __name__ == "__main__":
    asyncio.run(check())
    print("OC App Runner REST: identity, route and durable idempotency gates pass")
