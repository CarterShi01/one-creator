#!/usr/bin/env python3
"""P4 MCP binding shape and error mapping without FastMCP dependency."""

import asyncio
import os
import subprocess
import sys
import tempfile
import typing


HERE = os.path.dirname(os.path.abspath(__file__))
BRAIN = os.path.dirname(HERE)
sys.path.insert(0, BRAIN)
import _paths  # noqa: F401,E402
import _repo  # noqa: E402
import task_api  # noqa: E402
import task_policy as policy  # noqa: E402
from task_authorities import AuthoritySnapshot  # noqa: E402
from task_runtime import TaskRuntime, TaskScope  # noqa: E402
from task_store import TaskStore  # noqa: E402
contract_api = _repo.task_api()


class FakeMCP:
    def __init__(self):
        self.tools = {}

    def tool(self):
        def decorate(function):
            typing.get_type_hints(function)
            self.tools[function.__name__] = function
            return function
        return decorate


async def _io(function, *args, **kwargs):
    return function(*args, **kwargs)


def _extension():
    return {
        "schemaVersion": 1,
        "title": "P4 MCP binding",
        "objective": "Prove stable tool shapes.",
        "labels": {
            "kind": "quality", "intent": "validate", "source": "agent",
            "impact": "high", "urgency": "soon", "risk": "low",
            "horizon": "this-cycle", "tags": ["task-api"],
        },
        "projectRef": "project://one-creator",
        "goalRefs": [],
        "successCriteria": ["binding selftest passes"],
        "constraints": ["no transport-specific state"],
        "createdByRef": "agent://dev",
        "assignedAgentRef": "agent://dev",
        "coordinatorRef": None,
        "dependencyTaskRefs": [],
        "execution": {"mode": "self", "backendRef": None, "nativeRefs": []},
    }


def main():
    import_probe = subprocess.run(
        [sys.executable, "-c",
         "import sys;sys.path.insert(0,r'%s');import _paths,_repo;"
         "_repo.project_api=lambda:(_ for _ in ()).throw(RuntimeError('offline'));"
         "import task_api;print('PASS lazy import')" % BRAIN],
        capture_output=True, text=True,
    )
    assert import_probe.returncode == 0 and "PASS lazy import" in import_probe.stdout

    lazy_mcp = FakeMCP()
    original = task_api.task_runtime.TaskRuntime.from_identity
    calls = []
    try:
        task_api.task_runtime.TaskRuntime.from_identity = staticmethod(
            lambda *args, **kwargs: (calls.append(args), (_ for _ in ()).throw(RuntimeError("offline")))[1])
        task_api.register(lazy_mcp, io=_io, principal="worker", role="worker")
        assert calls == []

        async def unavailable():
            result = await lazy_mcp.tools["task_list"]()
            assert result == {"ok": False, "error": {
                "code": "task-runtime-unavailable", "message": "Task runtime is unavailable"}}

        asyncio.run(unavailable())
        assert len(calls) == 1
    finally:
        task_api.task_runtime.TaskRuntime.from_identity = original

    authority = AuthoritySnapshot()
    scope = TaskScope(
        principal="dev-worker", role="dev", effective_agent_ref="agent://dev",
        capabilities=frozenset({policy.CREATE_SELF}),
        visible_project_refs=frozenset({"project://one-creator"}),
        writable_project_refs=frozenset({"project://one-creator"}),
        delegate_agent_refs=frozenset(), coordinator_agent_refs=frozenset(),
        allowed_backend_refs=frozenset(),
        allowed_surface_refs=frozenset({"hand://cc-core/one-creator"}), cockpit=False,
        effective_hand_ref="hand://cc-core")
    store = TaskStore(os.path.join(tempfile.mkdtemp(prefix="oc-task-api-"), "tasks.db"))
    runtime = TaskRuntime(scope, store, authority)
    mcp = FakeMCP()
    task_api.register(mcp, io=_io, principal="dev-worker", role="dev", runtime=runtime)
    expected = {
        "task_send", "task_get", "task_list", "task_cancel",
        "task_claim", "task_report", "task_artifact", "task_complete",
    }
    assert set(mcp.tools) == expected

    async def exercise():
        created = await mcp.tools["task_send"](
            {"messageId": "msg-api", "role": "ROLE_USER", "parts": [{"text": "Do it"}]},
            {"tracking": "required", "executionMode": "self", "targetAgentRef": "agent://dev"},
            _extension())
        assert created["ok"] is True and created["kind"] == "task"
        task = created["task"]
        assert set(task) <= {"id", "contextId", "status", "artifacts", "history", "metadata"}
        assert contract_api.validate_core_document("Task", task) == []
        assert task["metadata"][contract_api.EXTENSION_URI]["labels"]["kind"] == "quality"
        assert created["revision"] == 1
        missing = await mcp.tools["task_get"]("missing")
        assert missing == {"ok": False, "error": {"code": "task-not-found", "message": "Task not found"}}
        claimed = await mcp.tools["task_claim"](
            task["id"], "hand://cc-core", created["revision"])
        assert claimed["ok"] is True and claimed["leaseToken"]
        assert claimed["handRef"] == "hand://cc-core"
        heartbeat = await mcp.tools["task_report"](
            task["id"], claimed["attemptId"], claimed["leaseToken"],
            claimed["revision"], claimed["attemptRevision"])
        assert heartbeat["ok"] is True and heartbeat["attemptRevision"] == 2
        artifact = await mcp.tools["task_artifact"](
            task["id"], claimed["attemptId"], claimed["leaseToken"],
            claimed["revision"], heartbeat["attemptRevision"],
            {"artifactId": "api-artifact", "parts": [{"url": "repo://one-creator/P4"}]})
        assert artifact["ok"] is True and artifact["revision"] == 3
        completed = await mcp.tools["task_complete"](
            task["id"], claimed["attemptId"], claimed["leaseToken"],
            artifact["revision"], artifact["attemptRevision"])
        assert completed["ok"] is True
        not_cancelable = await mcp.tools["task_cancel"](
            task["id"], expected_revision=completed["revision"])
        assert not_cancelable["error"]["code"] == "task-not-cancelable"
        listed = await mcp.tools["task_list"]()
        assert listed["ok"] is True and len(listed["tasks"]) == 1
        assert listed["nextPageToken"] == ""
        assert listed["pageSize"] == 50 and listed["totalSize"] == 1
        assert listed["taskMeta"][task["id"]]["revision"] == completed["revision"]
        list_wire = {key: listed[key] for key in ("tasks", "nextPageToken", "pageSize", "totalSize")}
        assert contract_api.validate_core_document("ListTasksResponse", list_wire) == []

    asyncio.run(exercise())
    print("PASS Task MCP binding and stable errors")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
