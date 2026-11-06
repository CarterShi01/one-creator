"""Resident projection stays provider-neutral while Hermes remains one adapter."""

from __future__ import annotations

import asyncio

from hermes.compat.oc_app.modules.resident.adapters.hermes import HERMES_PROVIDER_REF, HermesResidentProvider
from oc_app.modules.resident.application import ResidentApplication, ResidentProviderRegistration
from oc_app.modules.resident.domain import (
    automation_ref, connection_ref, parse_ref, run_ref,
)


class FakeSchedule:
    def __init__(self) -> None:
        self.jobs = {
            "daily-1": {
                "id": "daily-1", "name": "Daily", "prompt": "Summarize",
                "schedule": "0 9 * * *", "schedule_display": "每天 09:00",
                "enabled": True, "state": "idle", "deliver": "local",
                "skills": [], "last_status": "completed",
            },
        }

    async def list_schedules(self):
        return {"ok": True, "jobs": list(self.jobs.values()),
                "scheduler": {"provider": "fake-hermes", "state": "ready"}}

    async def get_schedule(self, job_id):
        return {"ok": True, "job": dict(self.jobs[job_id])}

    async def create_schedule(self, **command):
        job = {"id": "daily-2", "enabled": True, "state": "idle",
               "prompt": command["prompt"], "schedule": command["schedule"],
               "name": command.get("name") or "", "deliver": command.get("deliver") or "local",
               "skills": command.get("skills") or [], "model": command.get("model"),
               "provider": command.get("provider")}
        self.jobs[job["id"]] = job
        return {"ok": True, "job": dict(job)}

    async def update_schedule(self, job_id, updates):
        self.jobs[job_id].update(updates)
        return {"ok": True, "job": dict(self.jobs[job_id])}

    async def delete_schedule(self, job_id):
        self.jobs.pop(job_id)
        return {"ok": True, "deleted": True}

    async def pause_schedule(self, job_id, reason=None):
        self.jobs[job_id]["enabled"] = False
        return {"ok": True, "job": dict(self.jobs[job_id])}

    async def resume_schedule(self, job_id):
        self.jobs[job_id]["enabled"] = True
        return {"ok": True, "job": dict(self.jobs[job_id])}

    async def schedule_runs(self, job_id, offset=0, limit=50):
        return {"ok": True, "job_id": job_id, "runs": [{
            "filename": "2026-10-27.md", "size": 12, "modified": 100.0,
            "usage": {"total_tokens": 10},
        }], "total": 1, "offset": offset}

    async def schedule_run_output(self, job_id, filename):
        return {"ok": True, "job_id": job_id, "filename": filename,
                "content": "done", "usage": {"total_tokens": 10}}

    async def run_schedule_now(self, job_id):
        return {"ok": True, "job_id": job_id, "status": "running"}


class FakeInformation:
    def connections(self):
        return {
            "ok": True, "observed_at": "2026-10-27T01:00:00Z",
            "processor": {"runtime_state": "connected"},
            "capabilities": [],
            "connections": [{
                "id": "lark-ingress", "label": "飞书群消息", "group": "inbound",
                "kind": "connector", "provider": "LangBot", "state": "connected",
                "description": "Receive messages", "evidence": "identity ready",
            }],
        }


class BrokenDescriptor:
    provider_ref = "resident-provider://broken"

    async def describe(self):
        raise RuntimeError("private provider detail")


async def check() -> None:
    schedule = FakeSchedule()
    hermes = HermesResidentProvider(schedule, FakeInformation())
    app = ResidentApplication((ResidentProviderRegistration(
        descriptor=hermes, automations=hermes, connections=hermes,
    ),), clock=lambda: "2026-10-27T02:00:00Z")

    assert parse_ref(HERMES_PROVIDER_REF, expected="resident-provider") == ("hermes",)
    try:
        parse_ref("resident-automation://hermes/a%2fb", expected="resident-automation")
    except ValueError:
        pass
    else:
        raise AssertionError("non-canonical Resident ref was accepted")

    manifest = await app.manifest()
    assert manifest["schema"] == "oc.resident-manifest/1"
    assert manifest["counts"] == {"automations": 1, "connections": 1}
    assert manifest["providers"][0]["control_mode"] == "api-managed"
    assert "automation.schedule" in manifest["providers"][0]["offers"]

    listed = await app.list_automations()
    summary = listed["automations"][0]
    assert summary["ref"] == automation_ref("hermes", "daily-1")
    assert "instruction" not in summary and summary["instruction_available"] is True
    detail = await app.get_automation(summary["ref"])
    assert detail["automation"]["instruction"] == "Summarize"
    revision = detail["automation"]["revision"]

    invalid = await app.validate_automation({
        "name": "With context", "instruction": "Do it",
        "trigger": {"type": "schedule", "expression": "@daily"},
        "context_refs": ["project://one-creator"],
        "provider_ref": HERMES_PROVIDER_REF,
    })
    assert invalid["ok"] is False
    assert invalid["errors"][0]["code"] == "hermes-structured-context-unsupported"

    created = await app.create_automation({
        "name": "Created", "instruction": "Inspect OC",
        "trigger": {"type": "schedule", "expression": "@daily"},
        "output_policy": {"mode": "local"}, "provider_ref": HERMES_PROVIDER_REF,
        "idempotency_key": "create-daily-2",
    })
    created_ref = created["automation"]["ref"]
    assert created_ref == automation_ref("hermes", "daily-2")
    updated = await app.update_automation(summary["ref"], {"name": "Updated"}, revision)
    assert updated["automation"]["name"] == "Updated"
    conflict = await app.update_automation(summary["ref"], {"name": "Lost"}, revision)
    assert conflict["error"]["code"] == "resident-revision-conflict"
    current_revision = (await app.get_automation(summary["ref"]))["automation"]["revision"]
    paused = await app.pause_automation(summary["ref"], expected_revision=current_revision)
    assert paused["automation"]["state"] == "paused"
    current_revision = (await app.get_automation(summary["ref"]))["automation"]["revision"]
    resumed = await app.resume_automation(summary["ref"], current_revision)
    assert resumed["automation"]["state"] == "enabled"

    started = await app.start_run(summary["ref"])
    assert started["state"] == "running"
    runs = await app.list_runs(summary["ref"])
    one_run_ref = run_ref("hermes", "daily-1", "2026-10-27.md")
    assert runs["runs"][0]["ref"] == one_run_ref
    assert (await app.get_run(one_run_ref))["run"]["state"] == "succeeded"
    assert (await app.get_run_output(one_run_ref))["content"] == "done"

    connections = await app.list_connections()
    connection = connections["connections"][0]
    assert connection["ref"] == connection_ref("hermes", "lark-ingress")
    assert connection["state"] == "connected"
    assert (await app.get_connection(connection["ref"]))["connection"]["name"] == "飞书群消息"

    deleted = await app.delete_automation(created_ref)
    assert deleted["deleted_ref"] == created_ref

    partial = ResidentApplication((
        ResidentProviderRegistration(descriptor=hermes, automations=hermes, connections=hermes),
        ResidentProviderRegistration(descriptor=BrokenDescriptor()),
    ), clock=lambda: "2026-10-27T02:00:00Z")
    providers = await partial.list_providers()
    assert providers["partial"] is True
    assert {row["ref"] for row in providers["providers"]} == {HERMES_PROVIDER_REF}
    assert providers["sources"][1]["error"] == {"code": "resident-provider-unavailable"}


def main() -> int:
    asyncio.run(check())
    print("Resident domain: Hermes projection, opaque refs, writes, runs and partial providers pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
