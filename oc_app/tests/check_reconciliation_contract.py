"""Unified scope, exact review and Coverage commit contract."""

from __future__ import annotations

import asyncio
import json
import tempfile
from pathlib import Path

from oc_app.bootstrap.storage import storage_runtime
from oc_app.modules.reconciliation.adapters import ObjectDbReconciliationRepository
from oc_app.modules.reconciliation.application import ReconciliationApplication


NOW = "2026-11-05T00:00:00Z"


class Hands:
    def __init__(self): self.assistant_text = "Use one reconciliation protocol."

    def agents(self):
        return {"availability": "available", "observed_at": NOW,
                "data": [{"provider": "omnigent", "ref": "codex", "name": "Codex"}]}

    def sessions(self, **_query):
        return {"availability": "available", "observed_at": NOW,
                "data": [self.session("session-1")], "next_cursor": None}

    def session(self, ref):
        return {"provider": "omnigent", "ref": ref, "title": "Design session",
                "status": "idle", "agent_ref": "codex", "agent_name": "Codex",
                "updated_at": 1, "observed_at": NOW}

    def session_progress(self, ref, **_query):
        return {"session": self.session(ref), "items": [
            {"ref": "item-2", "type": "message", "role": "assistant",
             "text": self.assistant_text, "created_at": 2},
            {"ref": "item-1", "type": "message", "role": "user",
             "text": ("Update this session to OC. Authorization: Bearer "
                      "secret-token-123456789. key sk-abcdefghijklmnop"),
             "created_at": 1},
            {"ref": "hidden", "type": "reasoning", "role": "assistant",
             "text": "private chain", "created_at": 1},
        ], "next_cursor": None, "text_truncated": False, "observed_at": NOW}


class FlakyHands(Hands):
    def __init__(self):
        super().__init__()
        self.attempts = 0

    def session_progress(self, ref, **query):
        self.attempts += 1
        if self.attempts == 1:
            raise RuntimeError("temporary Provider read failure")
        return super().session_progress(ref, **query)


class Projects:
    def __init__(self): self.resources = {}
    def list_projects(self): return {"projects": [{"slug": "one-creator", "title": "One Creator"}]}
    def read_resource(self, _subject_ref, *, ref, **_query):
        if ref not in self.resources: raise FileNotFoundError(ref)
        return {"content": self.resources[ref]}
    def write_resource(self, _subject_ref, *, ref, body, **_command):
        self.resources[ref] = body
        return {"ref": ref}


class Team:
    def __init__(self): self.drafts = []
    def submit_draft(self, **command):
        self.drafts.append(command)
        return {"ok": True, "draft": command}


class Schedules:
    def __init__(self): self.jobs = []
    async def create_schedule(self, **command):
        self.jobs.append(command)
        return {"ok": True, "job": {"id": f"job-{len(self.jobs)}", **command}}
    async def pause_schedule(self, job_id, _reason=None): return {"ok": True, "job": {"id": job_id}}
    async def resume_schedule(self, job_id): return {"ok": True, "job": {"id": job_id}}
    async def update_schedule(self, job_id, updates): return {"ok": True, "job": {"id": job_id, **updates}}
    async def delete_schedule(self, job_id): return {"ok": True, "id": job_id}


def application(path: Path, hands=None):
    runtime = storage_runtime(path)
    runtime.initialize()
    projects = Projects()
    service = ReconciliationApplication(
        ObjectDbReconciliationRepository(factory=runtime.relational),
        actor_ref=lambda: "principal://founder", hands_api=hands or Hands(),
        project_api=projects, team_api=Team(), schedule_api=Schedules(),
        clock=lambda: NOW,
    )
    return runtime, projects, service


async def check() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-reconciliation-contract-") as directory:
        runtime, projects, service = application(Path(directory) / "object.db")
        preview = service.request(
            selector={"kind": "session", "session_ref": "session-1"},
            scope={"coverage": "uncovered"},
            target_policy={"project_ref": "project://one-creator"},
            idempotency_key="request-1",
        )
        assert preview["state"] == "awaiting_review"
        assert preview["plan"]["operations"][0]["action"] == "write_project_context"
        assert len(preview["candidate_coverage"]["session://omnigent/session-1"]) == 2
        with runtime.relational.read() as connection:
            run_doc = connection.execute("SELECT doc FROM reconcile_run").fetchone()["doc"]
            assert "Update this session" not in run_doc
            assert connection.execute("SELECT count(*) FROM reconcile_coverage").fetchone()[0] == 0

        try:
            await service.decide(run_ref=preview["run_ref"], plan_digest="0" * 64,
                                 decision="approve_exact")
        except ValueError:
            pass
        else:
            raise AssertionError("a stale digest must not apply")

        final = await service.decide(
            run_ref=preview["run_ref"], plan_digest=preview["plan_digest"],
            decision="approve_exact",
        )
        assert final["state"] == "finalized"
        assert len(projects.resources) == 1
        project_body = next(iter(projects.resources.values()))
        assert "private chain" not in project_body
        assert "secret-token-123456789" not in project_body
        assert "sk-abcdefghijklmnop" not in project_body
        assert "Bearer [REDACTED]" in project_body
        replay = service.request(
            selector={"kind": "session", "session_ref": "session-1"},
            target_policy={"project_ref": "project://one-creator"},
            idempotency_key="request-1",
        )
        assert replay["run_ref"] == preview["run_ref"]

        incremental = service.request(
            selector={"kind": "session", "session_ref": "session-1"},
            target_policy={"project_ref": "project://one-creator"},
            idempotency_key="request-2",
        )
        assert incremental["state"] == "finalized"
        assert incremental["plan"]["operations"][0]["action"] == "skip_evidence"
        checkpoint = service.repository.coverage(
            "principal://founder", "session://omnigent/session-1",
        )
        assert checkpoint is not None and len(checkpoint.committed_item_refs) == 2

        rescan = service.request(
            selector={"kind": "session", "session_ref": "session-1"},
            scope={"coverage": "all_available"},
            target_policy={"project_ref": "project://one-creator"},
            idempotency_key="request-all-available",
        )
        rescanned = await service.decide(
            run_ref=rescan["run_ref"], plan_digest=rescan["plan_digest"],
            decision="approve_exact",
        )
        assert len(projects.resources) == 1
        assert rescanned["receipts"][0]["result"]["deduped"] is True

        # A Provider rewrite with the same native item ref must become new
        # evidence instead of being hidden behind the old Coverage identity.
        service.hands_api.assistant_text = "Use one reviewed reconciliation protocol."
        rewritten = service.request(
            selector={"kind": "session", "session_ref": "session-1"},
            target_policy={"project_ref": "project://one-creator"},
            idempotency_key="request-rewrite",
        )
        assert rewritten["state"] == "awaiting_review"
        assert len(rewritten["candidate_coverage"]["session://omnigent/session-1"]) == 1

        chatgpt = json.dumps({"mapping": {
            "sys": {"message": {"id": "sys", "author": {"role": "system"},
                                  "content": {"parts": ["hidden instruction"]},
                                  "create_time": 0}},
            "user": {"message": {"id": "user", "author": {"role": "user"},
                                   "content": {"parts": ["Design a durable knowledge sync."]},
                                   "create_time": 1}},
            "assistant": {"message": {"id": "assistant", "author": {"role": "assistant"},
                                        "content": {"parts": ["Use Coverage checkpoints."]},
                                        "create_time": 2}},
        }})
        uploaded = service.request(
            selector={"kind": "upload"},
            upload={"name": "chatgpt.json", "content": chatgpt},
            target_policy={
                "project_ref": "project://one-creator",
                "team_candidate": {},
                "schedule_candidate": {
                    "name": "Weekly knowledge review",
                    "schedule": "0 9 * * 1",
                    "prompt": "Review the latest approved OC knowledge changes.",
                },
            },
            idempotency_key="chatgpt-upload-1",
        )
        body = uploaded["plan"]["operations"][0]["payload"]["body"]
        assert "Design a durable knowledge sync" in body
        assert "Use Coverage checkpoints" in body
        assert "hidden instruction" not in body
        assert uploaded["source_summary"][0]["retention"].startswith("request-scoped")
        assert [row["action"] for row in uploaded["plan"]["operations"]] == [
            "write_project_context", "create_team_draft", "create_schedule",
        ]
        try:
            await service.decide(
                run_ref=uploaded["run_ref"], plan_digest=uploaded["plan_digest"],
                decision="request_changes",
                target_policy={"project_ref": "project://one-creator"},
            )
        except ValueError as error:
            assert "request-scoped" in str(error)
        else:
            raise AssertionError("an upload cannot be replanned after its raw body is discarded")
        assert service.get(uploaded["run_ref"])["state"] == "awaiting_review"
        uploaded_final = await service.decide(
            run_ref=uploaded["run_ref"], plan_digest=uploaded["plan_digest"],
            decision="approve_exact",
        )
        assert uploaded_final["state"] == "finalized"
        assert service.team_api.drafts[0]["source"].startswith("reconciliation:")
        assert "Design a durable knowledge sync" in service.team_api.drafts[0]["body"]
        assert "hidden instruction" not in service.team_api.drafts[0]["body"]
        assert "[OC:rop_" in service.schedule_api.jobs[0]["name"]

        binding = await service.put_binding(
            selector={"kind": "agent", "agent_ref": "codex"},
            scope_policy={"coverage": "uncovered"},
            target_policy={"project_ref": "project://one-creator"},
            authorization_ref="authorization://founder/reconciliation",
            trigger={"kind": "schedule", "schedule": "0 2 * * *", "name": "Nightly context"},
        )
        assert binding["binding"]["trigger_ref"] == "schedule://job-2"
        first = service.trigger_binding(binding["binding"]["binding_ref"], "occurrence-1")
        second = service.trigger_binding(binding["binding"]["binding_ref"], "occurrence-1")
        assert first["run_ref"] == second["run_ref"]
        revised = await service.put_binding(
            binding_ref=binding["binding"]["binding_ref"],
            expected_revision=binding["binding"]["revision"],
            selector={"kind": "agent", "agent_ref": "codex"},
            scope_policy={"coverage": "uncovered"},
            target_policy={"project_ref": "project://one-creator"},
            authorization_ref="authorization://founder/reconciliation",
            trigger={"kind": "manual"},
        )
        assert revised["binding"]["trigger_ref"] is None
        revoked = await service.set_binding_state(
            binding_ref=revised["binding"]["binding_ref"], state="revoked",
            expected_revision=revised["binding"]["revision"],
        )
        try:
            await service.set_binding_state(
                binding_ref=revoked["binding"]["binding_ref"], state="active",
                expected_revision=revoked["binding"]["revision"],
            )
        except ValueError as error:
            assert "cannot be reactivated" in str(error)
        else:
            raise AssertionError("revoked SyncBinding must be terminal")

    with tempfile.TemporaryDirectory(prefix="oc-reconciliation-source-retry-") as directory:
        flaky = FlakyHands()
        _runtime, _projects, service = application(
            Path(directory) / "object.db", hands=flaky,
        )
        command = {
            "selector": {"kind": "session", "session_ref": "session-1"},
            "target_policy": {"project_ref": "project://one-creator"},
            "idempotency_key": "same-source-attempt",
        }
        try:
            service.request(**command)
        except RuntimeError:
            pass
        else:
            raise AssertionError("the first Provider failure must surface")
        recovered = service.request(**command)
        assert recovered["state"] == "awaiting_review"
        assert recovered["revision"] == 4
        assert flaky.attempts == 2


def main() -> int:
    asyncio.run(check())
    print("reconciliation contract: unified scope, exact review and Coverage commit pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
