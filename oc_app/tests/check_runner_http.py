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
from oc_app.modules.runtime_session.domain import RuntimeProviderUnavailable
from oc_app.platform.persistence.object_db import connect


class Runtime:
    def __init__(self) -> None:
        self.writes = 0; self.reads = 0; self.runtime_creates = 0
        self.pending_creates = 0; self.unavailable_creates = 0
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
    def create_managed_session(self, **arguments):
        self.runtime_creates += 1
        if arguments.get("idempotency_key") == "runtime:unavailable":
            self.unavailable_creates += 1
            if self.unavailable_creates == 1:
                raise RuntimeProviderUnavailable("managed create is disabled")
        if arguments.get("idempotency_key") == "runtime:pending":
            self.pending_creates += 1
            self.writes += 1
            # Runtime returns unknown after a POST whose response may have
            # been lost. The inner durable intent prevents another POST; the
            # HTTP fence must still let the next call enter reconciliation.
            return {"state": "unknown" if self.pending_creates == 1 else "bound"}
        return self._write("runtime/create-managed-session", arguments)
    def managed_session(self, binding_id):
        self.reads += 1
        return {"binding": {"binding_id": binding_id}, "session": {"status": "idle"}}
    def interrupt_managed_session(self, **arguments):
        return self._write("runtime/interrupt-managed-session", arguments)
    def archive_managed_session(self, **arguments):
        return self._write("runtime/archive-managed-session", arguments)
    def release_binding(self, **arguments):
        return self._write("runtime/release-binding", arguments)
    def create_orchestration(self, **arguments):
        return self._write("runtime/create-orchestration", arguments)
    def orchestration(self, orchestration_id):
        self.reads += 1
        return {"orchestration_id": orchestration_id, "state": "active", "revision": 1}
    def append_orchestration_step(self, orchestration_id, **arguments):
        return self._write("runtime/append-orchestration-step", {
            "orchestration_id": orchestration_id, **arguments,
        })
    def close_orchestration(self, orchestration_id, **arguments):
        return self._write("runtime/close-orchestration", {
            "orchestration_id": orchestration_id, **arguments,
        })


class Auth:
    async def __call__(self, request):
        token = request.headers.get("authorization", "").removeprefix("Bearer ")
        if token == "runner":
            return Principal(subject="alice", scopes=frozenset({"runner:claim", "runner:write", "runtime:session"}),
                             claims={"credential_kind": "runner", "projects": ("demo",),
                                     "hand": "r"})
        if token == "runner-no-runtime":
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
            app = RunnerHttpApplication(Auth(), runtime, runtime, runtime, runtime)  # type: ignore[arg-type]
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
            create = await request(
                app, "POST", "/v1/runner/runtime/sessions", key="runtime-create-1",
                body={
                    "runner_id": "r#prefect:1", "project_ref": "project://demo",
                    "provider_agent_ref": "agent-codex", "executor_kind": "codex",
                    "idempotency_key": "runtime:flow:card:execute",
                },
            )
            assert create[0] == 200
            assert create[1]["arguments"]["project_ref"] == "project://demo"
            snapshot = await request(
                app, "GET", "/v1/runner/runtime/session?binding_id=rtb_1",
            )
            assert snapshot[0] == 200 and snapshot[1]["session"]["status"] == "idle"
            no_runtime_scope = await request(
                app, "GET", "/v1/runner/runtime/session?binding_id=rtb_1",
                token="runner-no-runtime",
            )
            assert no_runtime_scope[0] == 403 and runtime.reads == 2
            cross_project = await request(
                app, "POST", "/v1/runner/runtime/sessions", key="runtime-create-other",
                body={
                    "runner_id": "r#prefect:1", "project_ref": "project://other",
                    "provider_agent_ref": "agent-codex", "executor_kind": "codex",
                    "idempotency_key": "runtime:flow:other:execute",
                },
            )
            assert cross_project[0] == 403
            pending_body = {
                "runner_id": "r#prefect:1", "project_ref": "project://demo",
                "provider_agent_ref": "agent-codex", "executor_kind": "codex",
                "idempotency_key": "runtime:pending",
            }
            ambiguous = await request(
                app, "POST", "/v1/runner/runtime/sessions",
                key="runtime-pending-http", body=pending_body,
            )
            adopted = await request(
                app, "POST", "/v1/runner/runtime/sessions",
                key="runtime-pending-http", body=pending_body,
            )
            assert ambiguous[1]["state"] == "unknown" and adopted[1]["state"] == "bound"
            assert runtime.pending_creates == 2, "ambiguous HTTP result was cached"
            unavailable_body = {
                "runner_id": "r#prefect:1", "project_ref": "project://demo",
                "provider_agent_ref": "agent-codex", "executor_kind": "codex",
                "idempotency_key": "runtime:unavailable",
            }
            unavailable = await request(
                app, "POST", "/v1/runner/runtime/sessions",
                key="runtime-unavailable-http", body=unavailable_body,
            )
            recovered_after_config = await request(
                app, "POST", "/v1/runner/runtime/sessions",
                key="runtime-unavailable-http", body=unavailable_body,
            )
            assert unavailable == (503, {
                "error": "runtime_provider_unavailable", "availability": "unavailable",
            })
            assert recovered_after_config[0] == 200
            assert runtime.unavailable_creates == 2, "failed HTTP fence was not released"

            archived = await request(
                app, "POST", "/v1/runner/runtime/archive",
                key="runtime-archive-rtb-1-rev-3", body={
                    "runner_id": "r#prefect:1", "binding_id": "rtb_1",
                    "expected_revision": 3,
                },
            )
            released = await request(
                app, "POST", "/v1/runner/runtime/release",
                key="runtime-release-rtb-1-rev-4", body={
                    "runner_id": "r#prefect:1", "binding_id": "rtb_1",
                    "expected_revision": 4,
                },
            )
            assert archived[0] == released[0] == 200
            assert archived[1]["ref"] == "runtime/archive-managed-session"
            assert released[1]["ref"] == "runtime/release-binding"

            orchestration = await request(
                app, "POST", "/v1/runner/runtime/orchestrations",
                key="runtime-orchestration-create", body={
                    "runner_id": "r#prefect:1", "project_ref": "project://demo",
                    "workitem_ref": "workitem://demo/wi-1",
                    "card_ref": "card://demo/unit/1",
                    "developer_role_ref": "agent://dev",
                    "reviewer_role_ref": "agent://reviewer",
                    "fixer_role_ref": "agent://fixer",
                    "idempotency_key": "flow:1", "max_fixer_rounds": 1,
                },
            )
            assert orchestration[0] == 200
            assert orchestration[1]["arguments"].get("runner_id") is None
            read_orchestration = await request(
                app, "GET",
                "/v1/runner/runtime/orchestration?orchestration_id=rto_1",
            )
            assert read_orchestration[0] == 200
            step_body = {
                "runner_id": "r#prefect:1", "orchestration_id": "rto_1",
                "expected_revision": 1, "step_key": "developer-1",
                "kind": "developer", "role_ref": "agent://dev",
                "binding_id": "rtb_1", "outcome": "produced",
                "evidence_sha256": "a" * 64, "attempt": 1,
            }
            step = await request(
                app, "POST", "/v1/runner/runtime/orchestration/steps",
                key="runtime-orchestration-step", body=step_body,
            )
            replayed_step = await request(
                app, "POST", "/v1/runner/runtime/orchestration/steps",
                key="runtime-orchestration-step", body=step_body,
            )
            assert step == replayed_step
            closed = await request(
                app, "POST", "/v1/runner/runtime/orchestration/close",
                key="runtime-orchestration-close", body={
                    "runner_id": "r#prefect:1", "orchestration_id": "rto_1",
                    "expected_revision": 2, "outcome": "failed",
                },
            )
            assert closed[0] == 200
            cross_project_orchestration = await request(
                app, "POST", "/v1/runner/runtime/orchestrations",
                key="runtime-orchestration-other", body={
                    "runner_id": "r#prefect:1", "project_ref": "project://other",
                    "workitem_ref": "workitem://other/wi-1",
                    "card_ref": "card://other/unit/1",
                    "developer_role_ref": "agent://dev",
                    "reviewer_role_ref": "agent://reviewer",
                    "fixer_role_ref": "agent://fixer", "idempotency_key": "flow:other",
                },
            )
            assert cross_project_orchestration[0] == 403
        finally:
            if previous is None: os.environ.pop("OC_STORAGE_ROOT", None)
            else: os.environ["OC_STORAGE_ROOT"] = previous


if __name__ == "__main__":
    asyncio.run(check())
    print("OC App Runner REST: identity, route and durable idempotency gates pass")
