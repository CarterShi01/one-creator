"""Human HTTP routes call active Module APIs directly."""

from __future__ import annotations

import asyncio
import json
import threading
from types import SimpleNamespace

from contexture import Principal, current_principal

from oc_app.http_api.application import build_module_route_api
from oc_app.http_api.routes import HUMAN_ROUTES
from oc_app.http_api.work import WorkHttpQuery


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

    async def list_schedules(self, **arguments):
        return {"schedules": []}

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

    def create_automation(self, proposal):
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

    def set_project_policy(self, **arguments):
        self.calls.append(("set_project_policy", arguments))
        return {"created": True, "policy": {"project": arguments["project"]}}

    def runtime_center(self, session_limit: int = 200):
        if self.parallel_barrier is not None:
            self.parallel_barrier.wait(timeout=2)
        arguments = {"session_limit": session_limit}
        self.calls.append(("runtime_center", arguments))
        return {"schema_version": "oc.runtime-center/3", "partial": False}

    def start_project_session(self, project: str, workspace_ref: str,
                              provider_agent_ref: str, idempotency_key: str):
        arguments = {
            "project": project,
            "workspace_ref": workspace_ref,
            "provider_agent_ref": provider_agent_ref,
            "idempotency_key": idempotency_key,
        }
        self.calls.append(("start_project_session", arguments))
        return {"schema_version": "oc.project-session-start/1",
                "session": {"ref": "project-session-1"}}

    def revoke_project_workspace(self, project: str, workspace_ref: str,
                                 expected_revision: int, reason: str):
        arguments = {
            "project": project, "workspace_ref": workspace_ref,
            "expected_revision": expected_revision, "reason": reason,
        }
        self.calls.append(("revoke_project_workspace", arguments))
        return {"changed": True, "automation_disabled": True}

    def task_execution(self, project: str, task_id: str, limit: int = 100):
        if self.parallel_barrier is not None:
            self.parallel_barrier.wait(timeout=2)
        self.calls.append(("task_execution", {"project": project, "task_id": task_id, "limit": limit}))
        return {"schema_version": "oc.task-execution/2", "task": {"id": task_id}}

    def create_manual(self, project: str, task_id: str, idempotency_key: str,
                      provider_agent_ref: str, dispatch_initial: bool = False):
        arguments = {"project": project, "task_id": task_id,
                     "idempotency_key": idempotency_key,
                     "provider_agent_ref": provider_agent_ref,
                     "dispatch_initial": dispatch_initial}
        self.calls.append(("create_manual", arguments))
        return {"binding": {"binding_id": "tsb_00000000000000000000000000000001"}}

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
    def list_tasks(self, project, *, include_archived=False, limit=500):
        return {"project": project, "board": f"{project}/_work", "count": 1,
                "tasks": [{"id": "41", "title": "Direct", "status": "ready"}],
                "truncated": False}

    def get_task(self, project, task_id):
        return {"project": project, "id": task_id, "title": "Direct", "status": "ready"}

    def ready_tasks(self, project, *, limit=200):
        return self.list_tasks(project, limit=limit)

    def task_graph(self, project, *, task_id=None, limit=1000):
        return {"project": project, "board": f"{project}/_work", "root_id": task_id or "",
                "cards": [], "links": [], "truncated": False}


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
        work_api=api, storage_health_api=api, schedule_api=api, audit_api=api,
        team_ops_api=api,
        infrastructure_api=api, operations_api=api, automation_control_api=api,
        project_workspace_api=api,
        runtime_center_api=api,
        task_execution_api=api, task_sessions_api=api, automation_api=api,
        project_api=api,
        external_tools_api=api,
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

    assert await request(app, "GET", "/v1/schedule/list") == (200, {"schedules": []})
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
    created_resident = await request(app, "POST", "/v1/resident/automations", body={
        "name": "Daily", "instruction": "Summarize OC",
        "trigger": {"type": "schedule", "expression": "@daily"},
        "context_refs": [], "output_policy": {"mode": "native-chat"},
        "provider_ref": "resident-provider://muse", "idempotency_key": "daily-1",
    })
    assert created_resident[0] == 201
    assert api.calls[-1][0] == "create_automation"
    assert (await request(app, "POST", "/v1/resident/automation-run/start", body={
        "automation_ref": "resident-automation://muse/daily",
        "idempotency_key": "run-1",
    }))[1]["state"] == "queued"
    assert (await request(app, "GET", "/v1/resident/connections?limit=50"))[0] == 200
    assert (await request(app, "GET", "/v1/receipts?limit=25"))[1]["limit"] == 25
    assert await request(app, "GET", "/v1/storage/health") == (200, {"available": False})
    assert (await request(app, "GET", "/v1/operations/catalog"))[1]["available"] is True
    assert await request(app, "GET", "/v1/system/external-tools") == (
        200, {"schema": "oc.external-tools/1", "count": 0, "external_tools": []},
    )
    runners = await request(app, "GET", "/v1/automation/runners")
    assert runners == (200, {"count": 1, "runners": [{"runner_ref": "beijing-pi"}]})
    assert api.calls[-1] == ("list_runners", {})
    created_runner = await request(app, "POST", "/v1/automation/runners", body={
        "runner_ref": "beijing-pi", "name": "Beijing Pi",
        "machine_ref": "machine://beijing", "hand": "pi",
        "agent_ref": "agent://pi", "status": "disabled",
    })
    assert created_runner[0] == 201 and created_runner[1]["created"] is True
    policy = await request(app, "POST", "/v1/automation/project", body={
        "project": "demo", "enabled": True, "max_concurrency": 2,
    })
    assert policy[0] == 200 and policy[1]["policy"]["project"] == "demo"
    workspace = await request(app, "POST", "/v1/project-workspace", body={
        "project": "demo", "machine_ref": "machine://beijing", "workspace": "/srv/demo",
    })
    assert workspace[0] == 200 and workspace[1]["workspace"]["project"] == "demo"
    runtime = await request(app, "GET", "/v1/runtime-center?session_limit=25")
    assert runtime == (200, {"schema_version": "oc.runtime-center/3", "partial": False})
    assert api.calls[-1] == ("runtime_center", {"session_limit": 25})
    project_session = await request(app, "POST", "/v1/runtime-session/start", body={
        "project": "demo", "workspace_ref": "workspace://demo",
        "provider_agent_ref": "pi",
        "idempotency_key": "founder-start-1",
    })
    assert project_session[0] == 201
    assert project_session[1]["session"]["ref"] == "project-session-1"
    assert api.calls[-1] == ("start_project_session", {
        "project": "demo", "workspace_ref": "workspace://demo",
        "provider_agent_ref": "pi",
        "idempotency_key": "founder-start-1",
    })
    revoked = await request(app, "POST", "/v1/runtime-workspace/revoke", body={
        "project": "demo", "workspace_ref": "workspace://demo",
        "expected_revision": 2, "reason": "machine retired",
    })
    assert revoked == (200, {"changed": True, "automation_disabled": True})
    assert api.calls[-1] == ("revoke_project_workspace", {
        "project": "demo", "workspace_ref": "workspace://demo",
        "expected_revision": 2, "reason": "machine retired",
    })
    overview = await request(
        app, "GET", "/v1/reconciliation/overview?agent_ref=codex&limit=25",
    )
    assert overview[0] == 200
    assert reconciliation.calls[-1] == (
        "overview", {"agent_ref": "codex", "limit": 25},
    )
    preview = await request(app, "POST", "/v1/reconciliation/request", body={
        "selector": {"kind": "session", "session_ref": "session-1"},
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
    execution = await request(app, "GET", "/v1/work/task-execution?project=demo&task_id=41")
    assert execution[1]["task"]["id"] == "41"
    api.parallel_barrier = threading.Barrier(2)
    parallel_runtime, parallel_execution = await asyncio.gather(
        request(app, "GET", "/v1/runtime-center?session_limit=25"),
        request(app, "GET", "/v1/work/task-execution?project=demo&task_id=41"),
    )
    api.parallel_barrier = None
    assert parallel_runtime[0] == 200 and parallel_execution[0] == 200
    manual = await request(app, "POST", "/v1/hands/task-sessions/start", body={
        "project": "demo", "task_id": "41", "idempotency_key": "manual-request-1",
        "provider_agent_ref": "pi", "dispatch_initial": False,
    })
    assert manual[0] == 201
    assert api.calls[-1][0] == "create_manual" and api.calls[-1][1]["dispatch_initial"] is False
    activated = await request(app, "POST", "/v1/hands/task-sessions/activate", body={
        "binding_id": "tsb_00000000000000000000000000000001",
        "expected_revision": 1,
    })
    assert activated[1]["binding"]["collaboration_state"] == "active"
    promotions = await request(
        app, "GET", "/v1/project-knowledge/promotions?project=demo&state=pending",
    )
    assert promotions[1]["project"] == "demo"
    decided = await request(app, "POST", "/v1/project-knowledge/decision", body={
        "promotion_id": "kpr_00000000000000000000000000000001",
        "decision": "approve", "expected_revision": 1,
    })
    assert decided[1]["promotion"]["state"] == "applied"
    assert await request(app, "GET", "/v1/schedule/list", token="bad") == (
        401, {"error": "unauthorized"},
    )

    controller = WorkHttpQuery(Auth(), WorkQueryAPI())
    sent = []
    scope = {"type": "http", "method": "GET", "path": "/v1/work/tasks",
             "query_string": b"project=demo&limit=25",
             "headers": [(b"authorization", b"Bearer human")]}
    assert await controller.try_handle(
        scope, lambda message: asyncio.sleep(0, result=sent.append(message))
    )
    page = json.loads(sent[1]["body"])
    assert sent[0]["status"] == 200 and page["board"] == "demo/_work"


def main() -> int:
    asyncio.run(check())
    print("OC App HTTP API: Task, supporting reads and authentication pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
