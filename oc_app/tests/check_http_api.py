"""Human HTTP routes call active Module APIs directly."""

from __future__ import annotations

import asyncio
import json
import threading
from types import SimpleNamespace

from contexture import Principal, current_principal

from oc_app.http_api.application import build_module_route_api
from oc_app.capabilities.action_catalog import ActionCatalog
from oc_app.http_api.routes import HUMAN_ROUTES
from oc_app.http_api.work import WorkHttpQuery
from oc_app.modules.work.application import WorkActor, WorkApplication
from oc_app.tests.check_work import MemoryStore


class Auth:
    async def __call__(self, request):
        if request.headers.get("authorization") != "Bearer human":
            return None
        return Principal(subject="alice", claims={"projects": ["demo"]})


class API:
    def __init__(self) -> None:
        self.calls = []
        self.parallel_barrier = None

    def create_task(self, **arguments):
        self.calls.append(("create_task", arguments))
        return {"ok": True, "principal": current_principal().subject,
                "task": {"id": "41", "title": arguments["title"]}}

    def move_task(self, **arguments):
        self.calls.append(("move_task", arguments))
        return {"ok": True, "task": {"id": arguments["task_id"],
                                       "status": arguments["status"]}}

    def list_receipts(self, limit: int = 200):
        return {"records": [], "limit": limit}

    def storage_health(self, **arguments):
        return {"available": False}

    def catalog(self, **arguments):
        return {"available": True, "buckets": {}}


    def list_providers(self, **arguments):
        self.calls.append(("list_providers", arguments))
        return {"count": 1, "providers": [{"name": "skillopt-sleep"}]}

    def manifest(self):
        self.calls.append(("resident_manifest", {}))
        return {"schema": "oc.resident-manifest/1", "providers": []}

    def list_automations(self, state: str = "", provider_ref: str = "",
                         limit: int = 100, cursor: str | None = None, **arguments):
        arguments = {**arguments, **({"state": state} if state else {}),
                     **({"provider_ref": provider_ref} if provider_ref else {}),
                     "limit": limit, **({"cursor": cursor} if cursor else {})}
        self.calls.append(("list_automations", arguments))
        return {"schema": "oc.resident-automations/1", "automations": []}

    def create_automation(self, proposal):  # must never be reachable over HTTP
        self.calls.append(("create_automation", proposal))
        return {"ok": True, "automation": {"ref": "resident-automation://muse/daily"}}

    def start_run(self, **arguments):
        self.calls.append(("start_run", arguments))
        return {"ok": True, "state": "queued"}

    def list_connections(self, **arguments):
        self.calls.append(("list_connections", arguments))
        return {"schema": "oc.resident-connections/1", "connections": []}

    def overview(self):
        return {"schema": "oc.external-tools/1", "count": 0, "external_tools": []}

    def list_runners(self, **arguments):
        self.calls.append(("list_runners", arguments))
        return {"count": 1, "runners": [{"runner_ref": "beijing-pi"}]}

    def create_runner(self, **arguments):
        self.calls.append(("create_runner", arguments))
        return {"created": True, "runner": {"runner_ref": arguments["runner_ref"]}}

    def set_workspace(self, **arguments):
        self.calls.append(("set_workspace", arguments))
        return {"created": True, "workspace": {"project": arguments["project"]}}

    def revoke_workspace(self, project: str, workspace_ref: str,
                         expected_revision: int, reason: str):
        arguments = {
            "project": project, "workspace_ref": workspace_ref,
            "expected_revision": expected_revision, "reason": reason,
        }
        self.calls.append(("revoke_workspace", arguments))
        return {"changed": True}

    def task_lease(self, task_id: str, project: str | None = None, limit: int = 100):
        if self.parallel_barrier is not None:
            self.parallel_barrier.wait(timeout=2)
        self.calls.append(("task_lease", {"project": project, "task_id": task_id, "limit": limit}))
        return {"project": project, "task_id": task_id, "lease": None, "timeline": []}

    def dispatch_status(self, project: str | None = None):
        if self.parallel_barrier is not None:
            self.parallel_barrier.wait(timeout=2)
        self.calls.append(("dispatch_status", {"project": project}))
        return {"paused": False, "projects": [], "held": [], "agents": []}

    def control_task(self, task_id: str, action: str, project: str | None = None,
                     note: str = "", expected_control_revision: int | None = None):
        self.calls.append(("control_task", {"project": project, "task_id": task_id,
                                            "action": action, "note": note}))
        return {"ok": True, "lease": {"state": "revoked" if action == "stop" else "active"}}

    def set_dispatch_pause(self, paused: bool, project: str | None = None, note: str = ""):
        self.calls.append(("set_dispatch_pause", {"paused": paused, "project": project}))
        return {"ok": True, "control": {"paused": paused}}

    def activate(self, binding_id: str, expected_revision: int | None = None):
        self.calls.append(("activate", {"binding_id": binding_id,
                                        "expected_revision": expected_revision}))
        return {"binding": {"binding_id": binding_id, "collaboration_state": "active"}}

    def list_knowledge_promotions(self, **arguments):
        self.calls.append(("list_knowledge_promotions", arguments))
        return {"project": arguments["project"], "promotions": [], "next_cursor": None}

    def decide_knowledge_promotion(self, promotion_id: str, **arguments):
        self.calls.append(("decide_knowledge_promotion", {"promotion_id": promotion_id, **arguments}))
        return {"promotion": {"promotion_id": promotion_id, "state": "applied"}}


class WorkQueryAPI:
    def list_tasks(self, *, project=None, include_archived=False, limit=500):
        return {"project": project, "count": 1,
                "tasks": [{"id": "41", "title": "Direct", "status": "ready"}],
                "truncated": False}

    def get_task(self, task_id, *, project=None):
        return {"project": project, "id": task_id, "title": "Direct", "status": "ready"}

    def ready_tasks(self, *, project=None, limit=200):
        return self.list_tasks(project=project, limit=limit)

    def task_graph(self, *, project=None, task_id=None, limit=1000):
        return {"project": project, "root_id": task_id or "",
                "cards": [], "links": [], "truncated": False}


async def query(controller, target):
    path, _, query_string = target.partition("?")
    sent = []
    handled = await controller.try_handle(
        {"type": "http", "method": "GET", "path": path,
         "query_string": query_string.encode(),
         "headers": [(b"authorization", b"Bearer human")]},
        lambda message: asyncio.sleep(0, result=sent.append(message)),
    )
    assert handled, target
    return sent[0]["status"], json.loads(sent[1]["body"])


async def check_project_optional_work() -> None:
    """ADR 0156 over HTTP: a Task needs no Project and its id alone addresses it."""

    work = WorkApplication(
        MemoryStore(), actor=lambda: WorkActor("alice", founder=True, allowed_projects=("demo",)),
        project_lookup=lambda slug: {"slug": slug},
    )
    app = build_module_route_api(SimpleNamespace(work_api=work), Auth())
    reads = WorkHttpQuery(Auth(), work)
    scoped = await request(app, "POST", "/v1/work/tasks", body={
        "project": "demo", "title": "Plan the launch",
    })
    loose = await request(app, "POST", "/v1/work/tasks", body={"title": "Book the venue"})
    assert scoped[0] == 201 and loose[0] == 201
    loose_id = loose[1]["task"]["id"]
    assert loose[1]["task"]["project"] is None
    assert loose[1]["task"]["ref"] == f"work://task/{loose_id}"
    assert "board" not in loose[1]["task"]

    status, everything = await query(reads, "/v1/work/tasks")
    assert status == 200 and everything["project"] is None
    assert [row["project"] for row in everything["tasks"]] == ["demo", None]
    status, unscoped = await query(reads, "/v1/work/tasks?project=none")
    assert status == 200 and [row["id"] for row in unscoped["tasks"]] == [loose_id]
    status, demo = await query(reads, "/v1/work/tasks?project=demo")
    assert [row["id"] for row in demo["tasks"]] == [scoped[1]["task"]["id"]]

    updated = await request(app, "POST", "/v1/work/tasks/update", body={
        "task_id": loose_id, "title": "Book the venue for June",
    })
    assert updated[0] == 200 and updated[1]["task"]["title"] == "Book the venue for June"
    commented = await request(app, "POST", "/v1/work/comments", body={
        "task_id": loose_id, "body": "Two options left",
    })
    assert commented[0] == 201
    comments = await request(app, "GET", f"/v1/work/comments?task_id={loose_id}")
    assert comments[1]["project"] is None and comments[1]["count"] == 1
    status, task = await query(reads, f"/v1/work/task?task_id={loose_id}")
    assert status == 200 and task["title"] == "Book the venue for June"
    status, _ = await query(reads, f"/v1/work/task?task_id={loose_id}&project=demo")
    assert status == 404, "a project given with a Task id must be the Task's own"
    mismatched = await request(app, "POST", "/v1/work/tasks/move", body={
        "project": "demo", "task_id": loose_id, "status": "running",
    })
    assert mismatched[0] == 404
    status, board = await query(reads, "/v1/work/board?status=ready&project=none")
    assert status == 200 and [row["id"] for row in board["tasks"]] == [loose_id]


class ReconciliationHTTPAPI:
    def __init__(self) -> None:
        self.calls = []

    def overview(self, agent_ref: str = "", limit: int = 100):
        self.calls.append(("overview", {"agent_ref": agent_ref, "limit": limit}))
        return {"schema_version": "oc.agent-knowledge/1", "sources": []}

    def get(self, run_ref: str):
        self.calls.append(("get", {"run_ref": run_ref}))
        return {"run_ref": run_ref, "state": "awaiting_review"}

    def request(self, **command):
        self.calls.append(("request", command))
        return {"run_ref": "rrun_" + "1" * 32, "state": "awaiting_review"}

    async def decide(self, **command):
        self.calls.append(("decide", command))
        return {"run_ref": command["run_ref"], "state": "finalized"}

    async def resume(self, **command):
        self.calls.append(("resume", command))
        return {"run_ref": command["run_ref"], "state": "finalized"}

    def list_bindings(self):
        return {"bindings": []}

    async def put_binding(self, **command):
        self.calls.append(("put_binding", command))
        return {"binding": command}

    async def set_binding_state(self, **command):
        self.calls.append(("set_binding_state", command))
        return {"binding": command}

    def trigger_binding(self, **command):
        self.calls.append(("trigger_binding", command))
        return {"run_ref": "rrun_" + "2" * 32, "state": "awaiting_review"}


async def request(app, method, target, *, token="human", body=None):
    path, _, query = target.partition("?")
    messages = iter([{"type": "http.request", "body": json.dumps(body or {}).encode(),
                      "more_body": False}])
    sent = []
    await app.try_handle(
        {"type": "http", "method": method, "path": path,
         "query_string": query.encode(),
         "headers": [(b"authorization", f"Bearer {token}".encode())]},
        lambda: asyncio.sleep(0, result=next(messages)),
        lambda message: asyncio.sleep(0, result=sent.append(message)),
    )
    return sent[0]["status"], json.loads(sent[1]["body"])


async def check() -> None:
    assert any(route.method == "POST" and route.path == "/v1/projects"
               for route in HUMAN_ROUTES), "Project is the single human-created content root"
    api = API()
    reconciliation = ReconciliationHTTPAPI()
    channels = SimpleNamespace(
        work_api=api, storage_health_api=api, audit_api=api,
        team_ops_api=api,
        infrastructure_api=api, operations_api=api,
        project_workspace_api=api, work_lease_api=api,
        project_api=api,
        external_tools_api=api,
        actions_api=ActionCatalog(),
        resident_api=api,
        reconciliation_api=reconciliation,
    )
    app = build_module_route_api(channels, Auth())
    created = await request(app, "POST", "/v1/work/tasks", body={
        "project": "demo", "title": "Direct Task", "execution_mode": "manual",
    })
    assert created[0] == 201 and created[1]["principal"] == "alice"
    assert api.calls[-1] == ("create_task", {
        "project": "demo", "title": "Direct Task", "execution_mode": "manual",
    })
    moved = await request(app, "POST", "/v1/work/tasks/move", body={
        "project": "demo", "task_id": "41", "status": "running",
    })
    assert moved == (200, {"ok": True, "task": {"id": "41", "status": "running"}})

    # OC schedules nothing and never writes or triggers an Agent's automation.
    assert not [row for row in HUMAN_ROUTES if row.path.startswith("/v1/schedule/")]
    assert not [row for row in HUMAN_ROUTES
                if row.path.startswith("/v1/resident/") and row.method != "GET"]
    providers = await request(app, "GET", "/v1/team/ops/providers")
    assert providers == (200, {"count": 1, "providers": [{"name": "skillopt-sleep"}]})
    assert await request(app, "GET", "/v1/resident/manifest") == (
        200, {"schema": "oc.resident-manifest/1", "providers": []},
    )
    automations = await request(
        app, "GET", "/v1/resident/automations?provider_ref=resident-provider%3A%2F%2Fmuse&limit=25",
    )
    assert automations[0] == 200
    assert api.calls[-1] == ("list_automations", {
        "provider_ref": "resident-provider://muse", "limit": 25,
    })
    assert all(call[0] not in {"create_automation", "start_run"} for call in api.calls)
    assert (await request(app, "GET", "/v1/resident/connections?limit=50"))[0] == 200
    assert (await request(app, "GET", "/v1/receipts?limit=25"))[1]["limit"] == 25
    assert await request(app, "GET", "/v1/storage/health") == (200, {"available": False})
    assert (await request(app, "GET", "/v1/operations/catalog"))[1]["available"] is True
    assert await request(app, "GET", "/v1/system/external-tools") == (
        200, {"schema": "oc.external-tools/1", "count": 0, "external_tools": []},
    )
    # Clients get the buttons and the one sentence, never the procedure.
    status, work_actions = await request(app, "GET", "/v1/actions?module=work")
    assert status == 200 and work_actions["count"] == 4
    assert {row["ref"] for row in work_actions["actions"]} == {
        "work/plan", "work/next", "work/explain", "work/tidy"}
    assert all(set(row) == {"ref", "module", "name", "title", "sentence", "target"}
               for row in work_actions["actions"])
    assert (await request(app, "GET", "/v1/actions"))[1]["count"] == 14
    workspace = await request(app, "POST", "/v1/project-workspace", body={
        "project": "demo", "machine_ref": "machine://beijing", "workspace": "/srv/demo",
    })
    assert workspace[0] == 200 and workspace[1]["workspace"]["project"] == "demo"
    revoked = await request(app, "POST", "/v1/project-workspace/revoke", body={
        "project": "demo", "workspace_ref": "workspace://demo",
        "expected_revision": 2, "reason": "machine retired",
    })
    assert revoked == (200, {"changed": True})
    assert api.calls[-1] == ("revoke_workspace", {
        "project": "demo", "workspace_ref": "workspace://demo",
        "expected_revision": 2, "reason": "machine retired",
    })
    stopped = await request(app, "POST", "/v1/work/lease/control", body={
        "project": "demo", "task_id": "41", "action": "stop", "note": "wrong approach",
    })
    assert stopped == (200, {"ok": True, "lease": {"state": "revoked"}})
    paused = await request(app, "POST", "/v1/work/dispatch/pause", body={"paused": True})
    assert paused[1]["control"]["paused"] is True
    overview = await request(
        app, "GET", "/v1/reconciliation/overview?agent_ref=codex&limit=25",
    )
    assert overview[0] == 200
    assert reconciliation.calls[-1] == (
        "overview", {"agent_ref": "codex", "limit": 25},
    )
    preview = await request(app, "POST", "/v1/reconciliation/request", body={
        "selector": {"kind": "upload"},
        "scope": {"coverage": "uncovered"},
        "target_policy": {"project_ref": "project://demo"},
        "idempotency_key": "http-request-1",
    })
    assert preview[0] == 201 and preview[1]["state"] == "awaiting_review"
    assert reconciliation.calls[-1][0] == "request"
    decided_reconciliation = await request(
        app, "POST", "/v1/reconciliation/decision", body={
            "run_ref": "rrun_" + "1" * 32,
            "plan_digest": "a" * 64, "decision": "approve_exact",
        },
    )
    assert decided_reconciliation[1]["state"] == "finalized"
    lease = await request(app, "GET", "/v1/work/lease?project=demo&task_id=41")
    assert lease[1]["task_id"] == "41"
    api.parallel_barrier = threading.Barrier(2)
    parallel_dispatch, parallel_lease = await asyncio.gather(
        request(app, "GET", "/v1/work/dispatch"),
        request(app, "GET", "/v1/work/lease?project=demo&task_id=41"),
    )
    api.parallel_barrier = None
    assert parallel_dispatch[0] == 200 and parallel_lease[0] == 200
    promotions = await request(
        app, "GET", "/v1/project-knowledge/promotions?project=demo&state=pending",
    )
    assert promotions[1]["project"] == "demo"
    decided = await request(app, "POST", "/v1/project-knowledge/decision", body={
        "promotion_id": "kpr_00000000000000000000000000000001",
        "decision": "approve", "expected_revision": 1,
    })
    assert decided[1]["promotion"]["state"] == "applied"
    assert await request(app, "GET", "/v1/resident/manifest", token="bad") == (
        401, {"error": "unauthorized"},
    )

    controller = WorkHttpQuery(Auth(), WorkQueryAPI())
    status, page = await query(controller, "/v1/work/tasks?project=demo&limit=25")
    assert status == 200 and page["project"] == "demo"
    status, page = await query(controller, "/v1/work/tasks")
    assert status == 200 and page["project"] is None, "project is optional for listings"
    status, error = await query(controller, "/v1/work/task")
    assert (status, error) == (400, {"error": "task_id_required"})

    await check_project_optional_work()


def main() -> int:
    asyncio.run(check())
    print("OC App HTTP API: Task, supporting reads and authentication pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
