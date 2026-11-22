"""Round-two confirmed defects, each through the real composition.

- The Agent roster label comes from the calling credential, not its client id (R1-1).
- A query the caller may not read answers 403, a missing one 404 (01-18 / 02-15).
- A blocked manual Task can be finished directly; the refusal names its reason (02-7).
- A text write without an etag only creates; replacing needs the etag (01-8).
- The HTTP Task create refuses internal parameters (02-5).
- Finishing or archiving a Task ends its open lease at once (02-9).
- ``GET /v1/work/context`` reads 262144 bytes by default (02-14).
- A lease event of an unknown kind is refused (02-26).
"""

from __future__ import annotations

import asyncio
import inspect
import json
import os
import tempfile
from pathlib import Path
from unittest.mock import patch

from contexture import Principal
from contexture.core.principal import bound

from oc_app.http_api.application import build_module_query_api, build_module_route_api
from oc_app.http_api.query import QueryController
from oc_app.modules.account.adapters import users
from oc_app.modules.project.adapters import ObjectDbProjectRepository
from oc_app.modules.project.domain import Project
from oc_app.modules.work.application.service import WorkApplication
from oc_app.tests.account_sql_fixture import account_store, bind
from oc_app.tests.content_fixture import content_fixture

NOW = "2026-11-22T08:00:00+00:00"
PERSON = Principal(subject="alice", claims={"credential_kind": "account_session"})
AGENT = Principal(subject="alice", client_id="oauth-client-claude",
                  claims={"credential_kind": "oauth_mcp", "hand": "Claude Code on laptop"})


class Auth:
    async def __call__(self, request):
        return PERSON if request.headers.get("authorization") == "Bearer human" else None


async def http(app, method: str, target: str, body: dict | None = None) -> tuple[int, dict]:
    path, _, query = target.partition("?")
    sent: list[dict] = []
    payload = json.dumps(body or {}).encode()

    async def receive():
        return {"type": "http.request", "body": payload, "more_body": False}

    async def send(message):
        sent.append(message)

    scope = {"type": "http", "method": method, "path": path, "query_string": query.encode(),
             "headers": [(b"authorization", b"Bearer human")]}
    queries_only = len(inspect.signature(app.try_handle).parameters) == 2
    handled = (await app.try_handle(scope, send) if queries_only
               else await app.try_handle(scope, receive, send))
    assert handled, target
    raw = b"".join(message.get("body", b"") for message in sent
                   if message["type"] == "http.response.body")
    return sent[0]["status"], json.loads(raw or b"{}")


async def _query_status(error: BaseException) -> int:
    controller = QueryController(Auth())
    sent: list[dict] = []

    async def send(message):
        sent.append(message)

    def fail():
        raise error

    await controller.invoke({"type": "http", "headers": [(b"authorization", b"Bearer human")]},
                            send, fail)
    return sent[0]["status"]


async def check() -> None:
    # 01-18 / 02-15: no permission is 403 everywhere; not found stays 404.
    assert await _query_status(PermissionError("project_access_denied")) == 403
    assert await _query_status(KeyError("missing")) == 404

    with (tempfile.TemporaryDirectory(prefix="oc-confirmed-defects-") as directory,
          content_fixture(directory) as content):
        path = Path(directory) / "object.db"
        store = account_store(path)
        with bind(store):
            users.ensure_owner("alice")
        ObjectDbProjectRepository(factory=store.factory).put(Project.model_validate({
            "slug": "apollo", "title": "Apollo", "tags": [], "description": "Apollo.",
            "owner_ref": "principal://alice", "revision": 1, "created_at": NOW, "updated_at": NOW,
        }), expected_revision=None)
        environment = {**content.environment, "OC_RUNTIME_PROFILE": "personal",
                       "OC_ACCOUNT_SESSION_SECRET": "confirmed-defects-secret-32-bytes",
                       "OC_MESSAGE_RECIPIENT_REF": "principal://alice"}
        with patch.dict(os.environ, environment, clear=False), bind(store):
            from oc_app.bootstrap.services import ApplicationServices

            services = ApplicationServices(goal_db_path=path, storage_root=directory,
                                           principal="alice", founder=True)
            work, leases = services.work_api, services.work_lease_api
            routes = build_module_route_api(services, Auth())
            queries = build_module_query_api(services, Auth())

            # R1-1: the roster label is the credential's own name.
            with bound(AGENT):
                holder = leases._holder("claude")
                assert holder["label"] == "Claude Code on laptop", holder
                assert holder["client_id"] == "oauth-client-claude"
                assert leases._via() == "Claude Code on laptop"

            with bound(PERSON):
                # 02-5: internal parameters are refused over HTTP.
                for internal in ({"_publish_materials": False}, {"plan_receipt_ref": "x"},
                                 {"lane_ref": "lane://x"}):
                    status, body = await http(routes, "POST", "/v1/work/tasks", {
                        "title": "Internal", "project": "apollo",
                        "acceptance": ["done"], **internal,
                    })
                    assert status == 422 and "unknown parameter" in body["error"], (internal, body)
                status, created = await http(routes, "POST", "/v1/work/tasks", {
                    "title": "First", "project": "apollo", "acceptance": ["done"],
                    "idempotency_key": "round-two-first",
                })
                assert status == 201, created
                first = created["task"]

                # 02-7: a blocked manual Task with done dependencies finishes directly.
                second = work.create_task("Second", project="apollo", acceptance=["done"],
                                          dependencies=[first["id"]])["task"]
                try:
                    work.move_task(second["id"], "done")
                except ValueError as error:
                    assert "dependencies are not complete" in str(error), error
                else:
                    raise AssertionError("a Task with open dependencies was finished")
                work.move_task(first["id"], "done")
                work.move_task(second["id"], "blocked")
                assert work.move_task(second["id"], "done")["task"]["status"] == "done"
                try:
                    work.move_task(second["id"], "done")
                except ValueError as error:
                    assert "cannot move to done directly" in str(error), error
                else:
                    raise AssertionError("a done Task was finished again")

                # 01-8: no etag means create only; replacing needs the etag.
                ref = "project://apollo/context/notes/meeting.md"
                status, page = await http(routes, "POST", "/v1/project-resources/write", {
                    "subject_ref": "project://apollo", "ref": ref, "body": "# Meeting\n",
                })
                assert status == 200, page
                status, body = await http(routes, "POST", "/v1/project-resources/write", {
                    "subject_ref": "project://apollo", "ref": ref, "body": "# Other\n",
                })
                assert status == 409 and "already exists" in body["detail"], body
                status, body = await http(routes, "POST", "/v1/project-resources/write", {
                    "subject_ref": "project://apollo", "ref": ref, "body": "# Meeting v2\n",
                    "expected_etag": page["etag"],
                })
                assert status == 200, body

                # 02-14: the context read has the MCP default budget.
                third = work.create_task("Third", project="apollo", acceptance=["done"])["task"]
                budgets: list[int] = []
                original = WorkApplication.context_view

                def recording(self, task_id, *, project=None, byte_budget=262_144):
                    budgets.append(byte_budget)
                    return original(self, task_id, project=project, byte_budget=byte_budget)

                with patch.object(WorkApplication, "context_view", recording):
                    status, view = await http(queries, "GET",
                                              f"/v1/work/context?task_id={third['id']}")
                assert status == 200, view
                assert budgets == [262_144], budgets

            # 02-9: a person finishing or archiving a Task ends its lease at once.
            with bound(PERSON):
                claimed = leases.claim_task(third["id"], "claude", project="apollo")
                lease_id = claimed["work"]["lease"]["lease_id"]
                work.move_task(third["id"], "done")
                lease = services.work_lease_repository.get(lease_id)
                assert lease["state"] == "revoked", lease
                assert lease["close"]["reason"] == "task-closed"
                fourth = work.create_task("Fourth", project="apollo", acceptance=["done"])["task"]
                claimed = leases.claim_task(fourth["id"], "claude", project="apollo")
                work.archive_task(fourth["id"])
                lease = services.work_lease_repository.get(claimed["work"]["lease"]["lease_id"])
                assert lease["state"] == "revoked", lease

                # 02-26: the timeline only takes known event kinds.
                try:
                    services.work_lease_repository.append_event(
                        lease, "invented", actor="alice", summary="x", at=NOW,
                    )
                except ValueError as error:
                    assert "unknown lease event kind" in str(error)
                else:
                    raise AssertionError("an unknown lease event kind was stored")


def main() -> int:
    asyncio.run(check())
    print("Confirmed defects: roster label, 403, blocked completion, create-only writes, "
          "internal parameters, lease close on finish, context budget and event kinds pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
