#!/usr/bin/env python3
"""P4 scoped Task runtime gate without MCP transport."""

import os
import sys
import tempfile


HERE = os.path.dirname(os.path.abspath(__file__))
BRAIN = os.path.dirname(HERE)
sys.path.insert(0, BRAIN)
import _paths  # noqa: F401,E402
import task_policy as policy  # noqa: E402
from task_authorities import AuthoritySnapshot  # noqa: E402
from task_errors import NotAllowed, TaskNotFound, ValidationError  # noqa: E402
from task_runtime import TaskRuntime, TaskScope  # noqa: E402
from task_store import EXTENSION_URI, TaskStore  # noqa: E402


def _extension(mode="self", assigned="agent://dev"):
    return {
        "schemaVersion": 1,
        "title": "Exercise P4 runtime",
        "objective": "Prove scoped Task operations.",
        "projectRef": "project://one-creator",
        "goalRefs": [],
        "successCriteria": ["runtime selftest passes"],
        "constraints": ["no Hermes adapter"],
        "createdByRef": "agent://dev" if mode == "self" else "principal://founder",
        "assignedAgentRef": assigned,
        "coordinatorRef": None,
        "dependencyTaskRefs": [],
        "execution": {"mode": mode, "backendRef": None, "nativeRefs": []},
    }


def _message(message_id):
    return {"messageId": message_id, "role": "ROLE_USER", "parts": [{"text": "Do it."}]}


def _scope(principal, agent_ref=None, hand_ref=None, cockpit=False, capabilities=()):
    return TaskScope(
        principal=principal,
        role="cockpit" if cockpit else "dev",
        effective_agent_ref=agent_ref,
        capabilities=frozenset(capabilities),
        visible_project_refs=frozenset({"project://one-creator"}),
        writable_project_refs=frozenset({"project://one-creator"}),
        delegate_agent_refs=frozenset({"agent://dev", "agent://qa", "agent://cto"}),
        coordinator_agent_refs=frozenset({"agent://cto"}),
        allowed_backend_refs=frozenset({"infra://hermes-kanban"}),
        allowed_surface_refs=frozenset({
            "hand://cc-core/one-creator", "hermes-webui://kanban"}),
        cockpit=cockpit,
        effective_hand_ref=hand_ref,
    )


def main():
    root = tempfile.mkdtemp(prefix="oc-task-runtime-")
    store = TaskStore(os.path.join(root, "tasks.db"))
    authority = AuthoritySnapshot()
    worker = TaskRuntime(
        _scope("dev-worker", "agent://dev", "hand://cc-core", capabilities={policy.CREATE_SELF}), store, authority)
    founder = TaskRuntime(
        _scope("founder", cockpit=True, capabilities={policy.DELEGATE, policy.ORCHESTRATE}),
        store, authority)
    outsider = TaskRuntime(
        _scope("qa-worker", "agent://qa", "hand://cc-core", capabilities={policy.CREATE_SELF}), store, authority)

    explicit = TaskRuntime.from_identity(
        "dev-worker", "worker", store=store,
        environ={
            "OC_TASK_AGENT_REF": "agent://dev",
            "OC_TASK_HAND_REF": "hand://cc-core",
            "OC_TASK_PROJECT_REFS": "project://one-creator",
        })
    assert explicit.scope.effective_agent_ref == "agent://dev"
    assert explicit.scope.effective_hand_ref == "hand://cc-core"
    assert explicit.scope.capabilities == frozenset({policy.CREATE_SELF})
    assert explicit.scope.allowed_backend_refs == frozenset()
    assert explicit.backend_adapters == {}
    try:
        TaskRuntime.from_identity(
            "external-worker", "worker", store=store,
            environ={
                "OC_TASK_AGENT_REF": "agent://external-worker",
                "OC_TASK_PROJECT_REFS": "project://one-creator",
            })
        raise AssertionError("environment cannot invent a Team AgentRef")
    except ValidationError:
        pass

    direct = worker.send(_message("msg-auto"), {"tracking": "auto"})
    assert direct["kind"] == "message" and direct["tracked"] is False

    created = worker.send(
        _message("msg-self"),
        {"tracking": "required", "executionMode": "self", "targetAgentRef": "agent://dev"},
        _extension())
    task = created["task"]
    assert created["kind"] == "task"
    assert "surfaceRef" not in task["metadata"][EXTENSION_URI]["execution"]
    assert worker.get(task["id"])["id"] == task["id"]
    assert [item["id"] for item in worker.list()["tasks"]] == [task["id"]]

    try:
        outsider.get(task["id"])
        raise AssertionError("unassigned worker must see not-found")
    except TaskNotFound:
        pass

    delegated_extension = _extension("delegated", "agent://qa")
    delegated = founder.send(
        _message("msg-delegate"),
        {"tracking": "required", "executionMode": "delegated", "targetAgentRef": "agent://qa"},
        delegated_extension)["task"]
    assert outsider.get(delegated["id"])["id"] == delegated["id"]

    try:
        worker.send(
            _message("msg-worker-delegate"),
            {"tracking": "required", "executionMode": "delegated", "targetAgentRef": "agent://qa"},
            _extension("delegated", "agent://qa"))
        raise AssertionError("worker cannot delegate")
    except NotAllowed:
        pass

    claim = worker.claim(task["id"], "hand://cc-core", task["revision"])
    assert claim["handRef"] == "hand://cc-core"
    assert claim["task"]["status"]["message"]["metadata"][EXTENSION_URI]["nextAction"]["surfaceRef"] \
        == "hand://cc-core/one-creator"
    heartbeat = worker.report(
        task["id"], claim["attemptId"], claim["leaseToken"], claim["revision"],
        claim["attemptRevision"])
    assert heartbeat["attemptRevision"] == 2
    artifact = {"artifactId": "p4-evidence", "parts": [{"url": "repo://one-creator/P4"}]}
    added = worker.artifact(
        task["id"], claim["attemptId"], claim["leaseToken"], claim["revision"],
        heartbeat["attemptRevision"], artifact)
    done = worker.complete(
        task["id"], claim["attemptId"], claim["leaseToken"], added["revision"],
        added["attemptRevision"])
    assert done["task"]["status"]["state"] == "TASK_STATE_COMPLETED"
    assert founder.get(task["id"], include_artifacts=True)["artifacts"] == [artifact]

    print("PASS scoped Task runtime core/executor operations")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
