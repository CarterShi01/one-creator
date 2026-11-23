"""Resident traverses the real Hermes HTTP adapter without becoming authority."""

from __future__ import annotations

import asyncio
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import threading
from urllib.parse import urlsplit

from hermes.compat.oc_app.modules.resident.adapters.hermes import HermesResidentProvider
from oc_app.modules.automation.reports.application import ResidentApplication, ResidentProviderRegistration
from hermes.compat.oc_app.modules.schedule.adapters.hermes import HermesScheduleProvider
from oc_app.modules.schedule.application import ScheduleActor, ScheduleApplication


class Ownership:
    def __init__(self) -> None:
        self.values = {"daily-1": "founder"}

    def owner_of(self, job_id): return self.values.get(job_id)
    def claim(self, job_id, principal): self.values[job_id] = principal
    def release(self, job_id, *, expected_owner=None): self.values.pop(job_id, None)


class InformationFixture:
    def connections(self):
        return {
            "ok": True, "observed_at": "2026-10-27T02:00:00Z",
            "processor": {"runtime_state": "connected"},
            "capabilities": [],
            "connections": [{
                "id": "lark-ingress", "label": "Lark ingress", "group": "inbound",
                "kind": "connector", "provider": "information-hermes",
                "state": "connected", "evidence": "identity fixture",
            }],
        }


class UnavailableSchedule:
    async def list_schedules(self):
        return {"ok": False, "error": {"code": "schedule-provider-unavailable"}}


class Handler(BaseHTTPRequestHandler):
    jobs = {"daily-1": {"id": "daily-1", "name": "Daily", "prompt": "Summarize",
                         "schedule": "0 9 * * *", "enabled": True, "deliver": "local"}}

    def log_message(self, *_args): pass

    def _body(self):
        size = int(self.headers.get("Content-Length", "0") or 0)
        return json.loads(self.rfile.read(size) or b"{}")

    def _send(self, status, value):
        raw = json.dumps(value).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _dispatch(self, method):
        if self.headers.get("Authorization") != "Bearer resident-key":
            return 401, {"ok": False, "error": {"code": "schedule-provider-unauthorized"}}
        parts = [part for part in urlsplit(self.path).path.split("/") if part]
        body = self._body() if method in {"POST", "PATCH"} else {}
        if parts == ["v1", "schedules"] and method == "GET":
            result = [dict(row) for row in self.jobs.values()]
        elif parts == ["v1", "schedules"] and method == "POST":
            ident = "created-1"
            self.jobs[ident] = {"id": ident, "enabled": True, "deliver": body.get("deliver") or "local",
                                "prompt": body["prompt"], "schedule": body["schedule"],
                                "name": body.get("name") or ident}
            result = dict(self.jobs[ident])
        elif parts == ["v1", "schedules", "status"]:
            result = {"provider": "hermes-cron", "running_here": {}}
        elif len(parts) == 3 and method == "GET":
            result = dict(self.jobs[parts[2]])
        elif len(parts) == 3 and method == "PATCH":
            self.jobs[parts[2]].update(body["updates"]); result = dict(self.jobs[parts[2]])
        elif len(parts) == 3 and method == "DELETE":
            self.jobs.pop(parts[2]); result = {"deleted": True, "job_id": parts[2]}
        elif parts[-1] == "runs" and method == "GET":
            result = {"job_id": parts[2], "runs": [{"filename": "run.md", "size": 4}],
                      "total": 1, "offset": 0, "limit": 50}
        elif "outputs" in parts and method == "GET":
            result = {"job_id": parts[2], "filename": parts[-1], "content": "done"}
        elif parts[-1] == "pause":
            self.jobs[parts[2]]["enabled"] = False; result = dict(self.jobs[parts[2]])
        elif parts[-1] == "resume":
            self.jobs[parts[2]]["enabled"] = True; result = dict(self.jobs[parts[2]])
        elif parts[-1] == "run":
            result = {"job_id": parts[2], "status": "running"}
        else:
            return 404, {"ok": False, "error": {"code": "not-found"}}
        return 200, {"ok": True, "result": result}

    def _handle(self, method): self._send(*self._dispatch(method))
    def do_GET(self): self._handle("GET")
    def do_POST(self): self._handle("POST")
    def do_PATCH(self): self._handle("PATCH")
    def do_DELETE(self): self._handle("DELETE")


async def exercise() -> None:
    ownership = Ownership()
    schedule = ScheduleApplication(
        HermesScheduleProvider(), ownership,
        actor=lambda: ScheduleActor("founder", permissions=frozenset({"schedule.manage"})),
    )
    hermes = HermesResidentProvider(schedule, InformationFixture())
    resident = ResidentApplication((ResidentProviderRegistration(
        descriptor=hermes, automations=hermes, connections=hermes,
    ),), clock=lambda: "2026-10-27T02:00:00Z")

    listed = await resident.list_automations()
    target = listed["automations"][0]
    assert target["name"] == "Daily"
    detail = await resident.get_automation(target["ref"])
    revision = detail["automation"]["revision"]
    updated = await resident.update_automation(target["ref"], {"name": "Updated"}, revision, "u-1")
    assert updated["automation"]["name"] == "Updated"
    assert (await schedule.get_schedule("daily-1"))["job"]["name"] == "Updated"

    revision = updated["automation"]["revision"]
    paused = await resident.pause_automation(target["ref"], "maintenance", revision, "p-1")
    assert paused["automation"]["state"] == "paused"
    revision = paused["automation"]["revision"]
    assert (await resident.resume_automation(target["ref"], revision, "r-1"))["automation"]["state"] == "enabled"
    assert (await resident.start_run(target["ref"], "run-1"))["state"] == "running"
    runs = await resident.list_runs(target["ref"])
    assert (await resident.get_run_output(runs["runs"][0]["ref"], "primary"))["content"] == "done"

    created = await resident.create_automation({
        "name": "Created", "instruction": "Inspect", "trigger": {"type": "schedule", "expression": "@daily"},
        "context_refs": [], "output_policy": {"mode": "local"},
        "provider_ref": hermes.provider_ref, "idempotency_key": "c-1",
    })
    assert ownership.owner_of("created-1") == "founder"
    assert (await schedule.get_schedule("created-1"))["job"]["name"] == "Created"
    await resident.delete_automation(created["automation"]["ref"],
                                     created["automation"]["revision"], "d-1")
    assert ownership.owner_of("created-1") is None

    manifest = await resident.manifest()
    assert manifest["providers"][0]["state"] == "ready"
    assert manifest["counts"]["connections"] == 1

    unavailable = HermesResidentProvider(UnavailableSchedule(), InformationFixture())
    degraded = ResidentApplication((ResidentProviderRegistration(
        descriptor=unavailable, automations=unavailable, connections=unavailable,
    ),), clock=lambda: "2026-10-27T02:10:00Z")
    degraded_manifest = await degraded.manifest()
    assert degraded_manifest["partial"] is True
    assert degraded_manifest["providers"][0]["state"] == "degraded"
    assert any(source.get("error", {}).get("code") == "schedule-provider-unavailable"
               for source in degraded_manifest["sources"])


def check() -> None:
    Handler.jobs = {"daily-1": {"id": "daily-1", "name": "Daily", "prompt": "Summarize",
                                "schedule": "0 9 * * *", "enabled": True, "deliver": "local"}}
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
    prior_url = os.environ.get("OC_HERMES_SCHEDULE_URL")
    prior_key = os.environ.get("OC_HERMES_SCHEDULE_KEY")
    os.environ["OC_HERMES_SCHEDULE_URL"] = f"http://127.0.0.1:{server.server_port}"
    os.environ["OC_HERMES_SCHEDULE_KEY"] = "resident-key"
    try:
        asyncio.run(exercise())
    finally:
        server.shutdown(); server.server_close(); thread.join(timeout=2)
        if prior_url is None: os.environ.pop("OC_HERMES_SCHEDULE_URL", None)
        else: os.environ["OC_HERMES_SCHEDULE_URL"] = prior_url
        if prior_key is None: os.environ.pop("OC_HERMES_SCHEDULE_KEY", None)
        else: os.environ["OC_HERMES_SCHEDULE_KEY"] = prior_key


if __name__ == "__main__":
    check()
    print("Resident Hermes: real HTTP adapter, ownership, writes, runs, and connections pass")
