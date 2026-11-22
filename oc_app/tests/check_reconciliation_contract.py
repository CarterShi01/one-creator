"""Upload-only scope and exact review contract."""

from __future__ import annotations

import asyncio
import json
import tempfile
from pathlib import Path

from oc_app.bootstrap.storage import storage_runtime
from oc_app.modules.reconciliation.adapters import ObjectDbReconciliationRepository
from oc_app.modules.reconciliation.application import ReconciliationApplication


NOW = "2026-11-05T00:00:00Z"


def conversation(assistant: str = "Use one reconciliation protocol.") -> str:
    """A ChatGPT export an Agent or person uploads; it carries a secret and a hidden turn."""

    return json.dumps({"mapping": {
        "sys": {"message": {"id": "sys", "author": {"role": "system"},
                              "content": {"parts": ["private chain"]}, "create_time": 0}},
        "user": {"message": {"id": "user", "author": {"role": "user"},
                               "content": {"parts": [
                                   "Update this session to OC. Authorization: Bearer "
                                   "secret-token-123456789. key sk-abcdefghijklmnop"]},
                               "create_time": 1}},
        "assistant": {"message": {"id": "assistant", "author": {"role": "assistant"},
                                    "content": {"parts": [assistant]}, "create_time": 2}},
    }})


class Projects:
    def __init__(self): self.resources = {}
    def list_projects(self): return {"projects": [{"slug": "one-creator", "title": "One Creator"}]}
    def read_resource(self, _subject_ref, *, ref, **_query):
        if ref not in self.resources: raise FileNotFoundError(ref)
        return {"content": self.resources[ref]}
    def write_resource(self, _subject_ref, *, ref, body, **_command):
        self.resources[ref] = body
        return {"ref": ref}


TEAM_BODY = ("schema: oc.team-graph-draft/1\nop: add_skill\nprofile: dev\nskill: sync-notes\n"
             "description: Keep notes in sync\ninstructions: Read the notes first.\n")


class Team:
    def __init__(self): self.drafts = []
    def create_draft(self, **command):
        self.drafts.append(command)
        return {"ok": True, "draft": command}


def application(path: Path):
    runtime = storage_runtime(path)
    runtime.initialize()
    projects = Projects()
    service = ReconciliationApplication(
        ObjectDbReconciliationRepository(factory=runtime.relational),
        actor_ref=lambda: "principal://founder",
        project_api=projects, team_api=Team(),
        clock=lambda: NOW,
    )
    return runtime, projects, service


async def check() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-reconciliation-contract-") as directory:
        runtime, projects, service = application(Path(directory) / "object.db")
        upload = {"name": "design.json", "content": conversation()}
        preview = service.request(
            selector={"kind": "upload"}, upload=upload,
            target_policy={"project_ref": "project://one-creator"},
            idempotency_key="request-1",
        )
        source_ref = preview["source_summary"][0]["source_ref"]
        assert preview["state"] == "awaiting_review"
        assert preview["plan"]["operations"][0]["action"] == "write_project_context"
        assert len(preview["candidate_coverage"][source_ref]) == 2
        with runtime.relational.read() as connection:
            run_doc = connection.execute("SELECT doc FROM reconcile_run").fetchone()["doc"]
            assert "Update this session" not in run_doc
            tables = {row[0] for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")}
            assert not tables & {"reconcile_binding", "reconcile_coverage"}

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
            selector={"kind": "upload"}, upload=upload,
            target_policy={"project_ref": "project://one-creator"},
            idempotency_key="request-1",
        )
        assert replay["run_ref"] == preview["run_ref"]

        # Uploading the same content again plans the same exact operation, and
        # applying it finds the deterministic artifact instead of writing twice.
        again = service.request(
            selector={"kind": "upload"}, upload=upload,
            target_policy={"project_ref": "project://one-creator"},
            idempotency_key="request-2",
        )
        assert again["state"] == "awaiting_review"
        assert again["plan"]["operations"] == preview["plan"]["operations"]
        reapplied = await service.decide(
            run_ref=again["run_ref"], plan_digest=again["plan_digest"],
            decision="approve_exact",
        )
        assert len(projects.resources) == 1
        assert reapplied["receipts"][0]["result"]["deduped"] is True

        # An upload with nothing selectable finishes without a review.
        hidden_only = json.dumps({"mapping": {"sys": {"message": {
            "id": "sys", "author": {"role": "system"},
            "content": {"parts": ["private chain"]}, "create_time": 0}}}})
        empty = service.request(
            selector={"kind": "upload"}, upload={"name": "hidden.json", "content": hidden_only},
            target_policy={"project_ref": "project://one-creator"},
            idempotency_key="request-empty",
        )
        assert empty["state"] == "finalized"
        assert empty["plan"]["operations"][0]["payload"]["reason"] == "no-new-evidence"

        # OC reads no Agent Sessions: every other source kind is refused.
        for selector in ({"kind": "session", "session_ref": "session-1"},
                         {"kind": "agent", "agent_ref": "codex"}, {"kind": "all"}):
            try:
                service.request(selector=selector, idempotency_key=f"refused-{selector['kind']}")
            except ValueError as error:
                assert "only uploaded sources" in str(error)
            else:
                raise AssertionError(f"a {selector['kind']} source was accepted")
        overview = service.overview()
        assert overview["availability"] == "upload-only" and overview["runs"]
        assert not {"bindings", "agents", "sources"} & set(overview)

        chatgpt = json.dumps({"mapping": {
            "sys": {"message": {"id": "sys", "author": {"role": "system"},
                                  "content": {"parts": ["hidden instruction"]},
                                  "create_time": 0}},
            "user": {"message": {"id": "user", "author": {"role": "user"},
                                   "content": {"parts": ["Design a durable knowledge sync."]},
                                   "create_time": 1}},
            "assistant": {"message": {"id": "assistant", "author": {"role": "assistant"},
                                        "content": {"parts": ["Use exact review plans."]},
                                        "create_time": 2}},
        }})
        # OC does not create schedules: a target that asks for one is not accepted.
        try:
            service.request(
                selector={"kind": "upload"},
                upload={"name": "chatgpt.json", "content": chatgpt},
                target_policy={"project_ref": "project://one-creator", "schedule_candidate": {
                    "name": "Weekly knowledge review", "schedule": "0 9 * * 1",
                    "prompt": "Review the latest approved OC knowledge changes.",
                }},
                idempotency_key="chatgpt-upload-0",
            )
        except ValueError as error:
            assert "schedule_candidate" in str(error)
        else:
            raise AssertionError("a schedule candidate must be refused")
        uploaded = service.request(
            selector={"kind": "upload"},
            upload={"name": "chatgpt.json", "content": chatgpt},
            target_policy={"project_ref": "project://one-creator",
                           "team_candidate": {"body": TEAM_BODY}},
            idempotency_key="chatgpt-upload-1",
        )
        body = uploaded["plan"]["operations"][0]["payload"]["body"]
        assert "Design a durable knowledge sync" in body
        assert "Use exact review plans" in body
        assert "hidden instruction" not in body
        assert uploaded["source_summary"][0]["retention"].startswith("request-scoped")
        assert [row["action"] for row in uploaded["plan"]["operations"]] == [
            "write_project_context", "create_team_draft",
        ]
        try:
            await service.decide(
                run_ref=uploaded["run_ref"], plan_digest=uploaded["plan_digest"],
                decision="request_changes",
                target_policy={"project_ref": "project://one-creator"},
            )
        except ValueError as error:
            assert "not allowed" in str(error)
        else:
            raise AssertionError("request_changes is gone: a new upload replaces a plan")
        assert "request_changes" not in uploaded["allowed_decisions"]
        assert service.get(uploaded["run_ref"])["state"] == "awaiting_review"
        uploaded_final = await service.decide(
            run_ref=uploaded["run_ref"], plan_digest=uploaded["plan_digest"],
            decision="approve_exact",
        )
        assert uploaded_final["state"] == "finalized"
        assert service.team_api.drafts[0]["source"].startswith("reconciliation:")
        # The Team draft carries only the requested change (a Team graph draft in
        # a managed Team); the uploaded evidence stays in the reviewed plan.
        assert service.team_api.drafts[0]["body"] == TEAM_BODY
        assert service.team_api.drafts[0]["project"] == ""
        assert "依据这次会话上传的" in service.team_api.drafts[0]["effect"]
        assert "Design a durable knowledge sync" not in service.team_api.drafts[0]["body"]

        # A managed Team refuses a Team change it could never apply, before any plan exists.
        service.team_api.check_draft_body = lambda body: (_ for _ in ()).throw(
            ValueError("Team draft body must be an oc.team-graph-draft/1 YAML document"))
        try:
            service.request(selector={"kind": "upload"}, upload={"name": "x", "content": "y"},
                            target_policy={"team_candidate": {"body": "Please add a reviewer."}},
                            idempotency_key="free-form-team")
        except ValueError as error:
            assert "oc.team-graph-draft/1" in str(error)
        else:
            raise AssertionError("an unapplicable Team change must be refused up front")
        assert service.repository.replay("principal://founder", "free-form-team") is None


def main() -> int:
    asyncio.run(check())
    print("reconciliation contract: upload-only scope and exact review pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
