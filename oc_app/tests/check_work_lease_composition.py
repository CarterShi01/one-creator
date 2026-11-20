"""The lease path through the real composition: services, Messages and MCP Tools."""

from __future__ import annotations

import asyncio
import os
import tempfile
from pathlib import Path
from unittest.mock import patch

from contexture.core.model.system_api import SystemAPI
from contexture.server.application import compile_parts

from oc_app.capabilities.work import WorkRole
from oc_app.modules.account.adapters import users
from oc_app.modules.project.adapters import ObjectDbProjectRepository
from oc_app.modules.project.domain import Project
from oc_app.tests.account_sql_fixture import account_store, bind
from oc_app.tests.content_fixture import content_fixture

NOW = "2026-11-09T08:00:00+00:00"


def _project(slug: str) -> Project:
    return Project.model_validate({
        "slug": slug, "title": slug.title(), "tags": ["category:product"],
        "description": f"Project {slug}.", "owner_ref": "principal://alice",
        "revision": 1, "created_at": NOW, "updated_at": NOW,
    })


async def check() -> None:
    with (tempfile.TemporaryDirectory(prefix="oc-lease-composition-") as directory,
          content_fixture(directory) as content):
        path = Path(directory) / "object.db"
        store = account_store(path)
        with bind(store):
            users.ensure_owner("alice")
        ObjectDbProjectRepository(factory=store.factory).put(
            _project("apollo"), expected_revision=None,
        )
        environment = {
            **content.environment,
            "OC_RUNTIME_PROFILE": "personal",
            "OC_ACCOUNT_SESSION_SECRET": "lease-composition-session-secret-32b",
            "OC_MESSAGE_RECIPIENT_REF": "principal://alice",
        }
        with patch.dict(os.environ, environment, clear=False), bind(store):
            from oc_app.bootstrap.services import ApplicationServices

            services = ApplicationServices(
                goal_db_path=path, storage_root=directory, principal="alice", founder=True,
            )
            leases, work = services.work_lease_api, services.work_api

            compiled = compile_parts(name="lease-composition", roots=(WorkRole,), channels=services)
            api = SystemAPI(compiled.disclosure)
            role = await api.open("work/claim")
            assert {tool["ref"] for tool in role["tools"]} == {
                "work/claim/register-agent", "work/claim/next-task", "work/claim/claim-task",
                "work/claim/report-progress", "work/claim/ask-human", "work/claim/submit-task",
                "work/claim/release-task", "work/claim/check-lease",
            }

            task = work.create_task("Write the release note", project="apollo",
                                    acceptance=["The note is published"])["task"]
            claimed = await api.invoke("work/claim/claim-task", {
                "project": "apollo", "task_id": task["id"], "agent": "claude",
            })
            token = claimed["work"]["lease"]["token"]
            # A Task with no dependents is the Root of its own affair.
            assert claimed["work"]["execution"]["execution_ref"] == "work/root-task-execution"
            assert claimed["work"]["inherited"]["dependencies"] == 0
            assert work.get_task(task["id"])["status"] == "running"

            reported = await api.invoke("work/claim/report-progress", {
                "lease": token, "summary": "Drafting",
            })
            assert reported["control"]["desired"] == "continue"

            # A question reaches the person as one durable Message without its text.
            asked = await api.invoke("work/claim/ask-human", {
                "lease": token, "question": "Mention the pricing change?",
            })
            inbox = services.message_api.list_messages()["messages"]
            waiting = [row for row in inbox
                       if row["message"]["message_type"] == "work.lease.waiting"]
            assert len(waiting) == 1
            assert "pricing" not in str(waiting[0])

            status = await api.invoke_read_only("work/dispatch-status")
            assert status["held"][0]["question"]["id"] == asked["question_id"]
            assert status["agents"][0]["agent"] == "claude"
            assert [row["registered"] for row in status["agents"]] == [True]

            # Allowing an Agent over MCP puts it on the roster at once: it is
            # read from the person's live authorizations, with the name the
            # Agent's client registered and nothing of the credential itself.
            registered = services.account_oauth.register_client(
                client_name="Claude Code", redirect_uris=["http://127.0.0.1:53999/callback"],
            )
            issued = services.account_api.issue_credential(
                "oauth-roster-fixture", owner="alice", engine="mcp", kind="oauth_mcp",
                ttl_seconds=3600, oauth_client_id=registered["client_id"],
                oauth_resource="https://oc.example/mcp", oauth_scopes=["oc:mcp"],
            )
            status = await api.invoke_read_only("work/dispatch-status")
            connection = [row for row in status["agents"] if not row["registered"]]
            assert len(connection) == 1 and connection[0]["label"] == "Claude Code"
            assert connection[0]["client_id"] == registered["client_id"]
            assert issued["token"] not in str(status) and "oauth-roster-fixture" not in str(status)
            # Revoking the authorization takes it off the roster.
            services.account_api.revoke_credential("oauth-roster-fixture", owner="alice", kind="oauth_mcp")
            status = await api.invoke_read_only("work/dispatch-status")
            assert [row["registered"] for row in status["agents"]] == [True]

            await api.invoke("work/answer-task-question", {
                "project": "apollo", "task_id": task["id"], "answer": "Yes",
            })
            inbox = services.message_api.list_messages()["messages"]
            assert not [row for row in inbox
                        if row["message"]["message_type"] == "work.lease.waiting"]
            lease_view = await api.invoke_read_only("work/task-lease", {
                "project": "apollo", "task_id": task["id"],
            })
            assert [event["kind"] for event in lease_view["timeline"]] == [
                "claimed", "progress", "asked", "answered",
            ]
            assert "token" not in str(lease_view)

            subject = f"work://task/{task['id']}"
            work.write_context(subject, ref="findings.md", body="Published the note.")
            work.write_context(subject, ref="acceptance.md",
                               body="Checked the page.\n\nOC-ACCEPTANCE: PASS\n")
            done = await api.invoke("work/claim/submit-task", {"lease": token})
            assert done["ok"] and done["task"]["status"] == "done"
            kinds = {row["message"]["message_type"]
                     for row in services.message_api.list_messages()["messages"]}
            assert "work.lease.completed" in kinds

            # The audit trail names the Task, never the lease token.
            receipts = services.audit_api.list_receipts(50)["records"]
            lease_receipts = [row for row in receipts
                              if str(row.get("receipt_id", "")).startswith("work-lease:")]
            assert lease_receipts and token not in str(receipts)
            assert f"work://task/{task['id']}" in str(lease_receipts)

            # ADR 0156: over MCP a Task needs no Project and is addressed by its id.
            loose = (await api.invoke("work/create-task", {
                "title": "Collect launch feedback", "acceptance": ["Feedback is summarized"],
            }))["task"]
            assert loose["project"] is None and loose["ref"] == f"work://task/{loose['id']}"
            unscoped = await api.invoke_read_only("work/list-tasks", {"project": "none"})
            assert [row["id"] for row in unscoped["tasks"]] == [loose["id"]]
            everything = await api.invoke_read_only("work/list-tasks", {})
            assert loose["id"] in {row["id"] for row in everything["tasks"]}
            apollo = await api.invoke_read_only("work/list-tasks", {"project": "apollo"})
            assert [row["id"] for row in apollo["tasks"]] == [task["id"]]
            renamed = await api.invoke("work/update-task", {
                "task_id": loose["id"], "title": "Collect and summarize launch feedback",
            })
            assert renamed["task"]["title"] == "Collect and summarize launch feedback"
            loose_claim = await api.invoke("work/claim/claim-task", {
                "task_id": loose["id"], "agent": "claude",
            })
            assert loose_claim["work"]["task"]["project"] is None
            loose_view = await api.invoke_read_only("work/task-lease", {"task_id": loose["id"]})
            assert loose_view["lease"]["state"] == "active"
            await api.invoke("work/claim/release-task", {
                "lease": loose_claim["work"]["lease"]["token"], "reason": "Later",
            })

            paused = await api.invoke("work/set-dispatch-pause", {"paused": True})
            assert paused["control"]["paused"] is True
            idle = await api.invoke("work/claim/next-task", {"agent": "claude"})
            assert idle["work"] is None and idle["reason"] == "paused"


def main() -> int:
    asyncio.run(check())
    print("Work lease composition: services, Messages, audit and MCP Tools pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
