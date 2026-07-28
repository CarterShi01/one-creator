#!/usr/bin/env python3
"""P5: self and peer Task E2E with Hermes imports explicitly unavailable."""

import importlib.abc
import os
import sys
import tempfile


class BlockHermes(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname == "hermes_cli" or fullname.startswith("hermes_cli."):
            raise ModuleNotFoundError("Hermes is intentionally unavailable in P5")
        return None


sys.meta_path.insert(0, BlockHermes())

HERE = os.path.dirname(os.path.abspath(__file__))
BRAIN = os.path.dirname(HERE)
sys.path.insert(0, BRAIN)
import _paths  # noqa: F401,E402
from task_authorities import AuthoritySnapshot  # noqa: E402
from task_errors import Conflict, NotAllowed, TaskNotFound  # noqa: E402
from task_runtime import TaskRuntime  # noqa: E402
from task_store import EXTENSION_URI, TaskStore  # noqa: E402


PROJECT = "project://one-creator"


def _extension(mode, assigned, created_by, objective):
    return {
        "schemaVersion": 1,
        "title": objective[:80],
        "objective": objective,
        "projectRef": PROJECT,
        "goalRefs": [],
        "successCriteria": ["Terminal Artifact is persisted"],
        "constraints": ["Hermes is unavailable"],
        "createdByRef": created_by,
        "assignedAgentRef": assigned,
        "coordinatorRef": None,
        "dependencyTaskRefs": [],
        "execution": {"mode": mode, "backendRef": None, "nativeRefs": []},
    }


def _message(message_id, text):
    return {"messageId": message_id, "role": "ROLE_USER", "parts": [{"text": text}]}


def _finish(runtime, task, artifact_id):
    claim = runtime.claim(task["id"], runtime.scope.effective_hand_ref, task["revision"])
    heartbeat = runtime.report(
        task["id"], claim["attemptId"], claim["leaseToken"],
        claim["revision"], claim["attemptRevision"])
    artifact = {
        "artifactId": artifact_id,
        "parts": [{"url": "repo://one-creator/evidence/%s" % artifact_id}],
    }
    added = runtime.artifact(
        task["id"], claim["attemptId"], claim["leaseToken"],
        claim["revision"], heartbeat["attemptRevision"], artifact)
    completed = runtime.complete(
        task["id"], claim["attemptId"], claim["leaseToken"],
        added["revision"], added["attemptRevision"])
    return completed["task"], artifact


def main():
    root = tempfile.mkdtemp(prefix="oc-task-p5-")
    database = os.path.join(root, "tasks.db")
    store = TaskStore(database)
    authority = AuthoritySnapshot()
    assert "hermes_cli" not in sys.modules

    claude = TaskRuntime.from_identity(
        "claude-principal", "worker", store=store, authority=authority,
        environ={"OC_TASK_AGENT_REF": "agent://claude-code",
                 "OC_TASK_HAND_REF": "hand://cc-core",
                 "OC_TASK_PROJECT_REFS": PROJECT})
    codex = TaskRuntime.from_identity(
        "codex-principal", "worker", store=store, authority=authority,
        environ={"OC_TASK_AGENT_REF": "agent://codex",
                 "OC_TASK_HAND_REF": "hand://codex-windows-dev",
                 "OC_TASK_PROJECT_REFS": PROJECT})
    founder = TaskRuntime.from_identity(
        "founder", "cockpit", store=store, authority=authority, environ={})
    assert claude.scope.effective_agent_ref == "agent://claude-code"
    assert claude.scope.effective_hand_ref == "hand://cc-core"
    assert "task:delegate" in claude.scope.capabilities
    assert claude.scope.delegate_agent_refs == frozenset({"agent://codex"})
    assert codex.scope.effective_agent_ref == "agent://codex"
    assert codex.scope.effective_hand_ref == "hand://codex-windows-dev"
    assert founder.scope.cockpit is True and founder.scope.allowed_backend_refs == frozenset()

    self_request = _message("p5-self", "Implement one direct Task without Hermes.")
    self_extension = _extension(
        "self", "agent://claude-code", "agent://claude-code", "Direct self Task")
    self_task = claude.send(
        self_request,
        {"tracking": "required", "executionMode": "self",
         "targetAgentRef": "agent://claude-code"},
        self_extension,
    )["task"]
    completed_self, self_artifact = _finish(claude, self_task, "p5-self-artifact")
    assert completed_self["status"]["state"] == "TASK_STATE_COMPLETED"

    delegated_request = _message("p5-delegate", "Ask Codex to finish a peer Task.")
    delegated_extension = _extension(
        "delegated", "agent://codex", "principal://founder", "Peer delegated Task")
    delegated = founder.send(
        delegated_request,
        {"tracking": "required", "executionMode": "delegated",
         "targetAgentRef": "agent://codex"},
        delegated_extension,
    )["task"]
    assert [item["id"] for item in codex.list()["tasks"]] == [delegated["id"]]
    try:
        claude.get(delegated["id"])
        raise AssertionError("unassigned peer must not read another Agent's Task")
    except TaskNotFound:
        pass
    completed_peer, peer_artifact = _finish(codex, delegated, "p5-peer-artifact")
    assert completed_peer["status"]["state"] == "TASK_STATE_COMPLETED"

    agent_peer_extension = _extension(
        "delegated", "agent://codex", "agent://claude-code", "Agent A to Agent B Task")
    agent_peer = claude.send(
        _message("p5-agent-peer", "Claude Code delegates directly to Codex."),
        {"tracking": "required", "executionMode": "delegated",
         "targetAgentRef": "agent://codex"},
        agent_peer_extension,
    )["task"]
    completed_agent_peer, _ = _finish(codex, agent_peer, "p5-agent-peer-artifact")
    assert completed_agent_peer["status"]["state"] == "TASK_STATE_COMPLETED"

    old = founder.get(self_task["id"], include_artifacts=True)
    assert old["artifacts"] == [self_artifact]
    follow_extension = _extension(
        "delegated", "agent://codex", "principal://founder", "Refine direct Task result")
    follow = founder.send(
        _message("p5-follow-up", "Refine the completed Task result."),
        {"tracking": "required", "executionMode": "delegated",
         "targetAgentRef": "agent://codex"},
        follow_extension,
        context_id=old["contextId"],
        reference_task_ids=[old["id"]],
    )["task"]
    parallel = founder.send(
        _message("p5-follow-up-parallel", "Review the same result independently."),
        {"tracking": "required", "executionMode": "delegated",
         "targetAgentRef": "agent://codex"},
        follow_extension,
        context_id=old["contextId"],
        reference_task_ids=[old["id"]],
    )["task"]
    assert follow["id"] != old["id"] != parallel["id"]
    assert follow["id"] != parallel["id"]
    assert follow["contextId"] == parallel["contextId"] == old["contextId"]
    assert follow["history"][0]["referenceTaskIds"] == [old["id"]]
    assert old["status"]["state"] == "TASK_STATE_COMPLETED"
    try:
        store.transition(old["id"], "TASK_STATE_WORKING", old["revision"],
                         old["status"]["message"])
        raise AssertionError("retry must never revive the terminal Task")
    except Conflict:
        pass

    # Simulated Brain restart: discard every runtime/store object and reopen the same DB.
    restarted_store = TaskStore(database)
    restarted_founder = TaskRuntime.from_identity(
        "founder", "cockpit", store=restarted_store, authority=AuthoritySnapshot(), environ={})
    replay = restarted_founder.send(
        delegated_request,
        {"tracking": "required", "executionMode": "delegated",
         "targetAgentRef": "agent://codex"},
        delegated_extension,
    )["task"]
    assert replay["id"] == delegated["id"]
    assert restarted_founder.get(completed_peer["id"], include_artifacts=True)["artifacts"] \
        == [peer_artifact]
    same_context = restarted_store.list(context_id=old["contextId"])
    assert {item["id"] for item in same_context["tasks"]} >= {old["id"], follow["id"], parallel["id"]}

    backend_extension = _extension(
        "orchestrated", "agent://hermes", "principal://founder", "Forbidden P5 backend")
    backend_extension["execution"].update({
        "backendRef": "infra://hermes-kanban", "surfaceRef": "hermes-webui://kanban"})
    backend_extension["coordinatorRef"] = "agent://hermes"
    try:
        restarted_founder.send(
            _message("p5-backend-denied", "Do not activate Hermes yet."),
            {"tracking": "required", "executionMode": "orchestrated",
             "targetAgentRef": "agent://hermes"},
            backend_extension,
        )
        raise AssertionError("P5 must keep backend writes disabled")
    except NotAllowed:
        pass

    assert "hermes_cli" not in sys.modules
    print("PASS P5 self/peer/follow-up/restart with Hermes unavailable")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
