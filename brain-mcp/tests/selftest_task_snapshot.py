#!/usr/bin/env python3
"""Vendor-free Task snapshot source and egress regression."""

import os
import sys
import tempfile
import types


HERE = os.path.dirname(os.path.abspath(__file__))
BRAIN = os.path.dirname(HERE)
sys.path.insert(0, BRAIN)
import _paths  # noqa: F401,E402
import egress  # noqa: E402
import snapshot  # noqa: E402
import tasks as task_source  # noqa: E402
from task_store import EXTENSION_URI, TaskStore  # noqa: E402


def _metadata():
    return {EXTENSION_URI: {
        "schemaVersion": 1,
        "title": "Publish Task snapshot",
        "objective": "Make Task truth consumable by Cockpit.",
        "projectRef": "project://one-creator",
        "goalRefs": [],
        "successCriteria": ["Snapshot is tasks-first"],
        "constraints": ["Do not leak history bodies"],
        "createdByRef": "principal://founder",
        "assignedAgentRef": "agent://dev-codex",
        "coordinatorRef": None,
        "dependencyTaskRefs": [],
        "execution": {"mode": "self", "backendRef": None, "nativeRefs": []},
    }}


def main():
    root = tempfile.mkdtemp(prefix="oc-task-snapshot-")
    missing = os.path.join(root, "missing.db")
    try:
        TaskStore.open_existing(missing)
        raise AssertionError("missing Store must remain unavailable")
    except FileNotFoundError:
        pass
    assert not os.path.exists(missing)

    store = TaskStore(os.path.join(root, "tasks.db"))
    task = store.create(
        "founder",
        {"messageId": "snapshot-task", "role": "ROLE_USER",
         "parts": [{"text": "private request body"}]},
        _metadata())
    store.claim(
        task["id"], "agent://dev-codex", "hand://codex-windows-dev",
        "hand://codex-windows-dev/one-creator", task["revision"])
    read_store = TaskStore.open_existing(store.path)
    assert read_store._read_only is True
    raw = task_source.brain(store=read_store)
    projected = egress.tasks(raw)
    assert len(projected) == 1 and projected[0]["id"] == task["id"]
    assert projected[0]["contextId"] == task["contextId"]
    assert projected[0]["artifacts"] == []
    assert projected[0]["attempt"]["executorRef"] == "agent://dev-codex"
    assert projected[0]["attempt"]["handRef"] == "hand://codex-windows-dev"
    assert "surfaceRef" not in projected[0]["metadata"][EXTENSION_URI]["execution"]
    assert "lease" not in str(projected[0]["attempt"]).lower()
    assert "history" not in projected[0] and "revision" not in projected[0]
    assert "private request body" not in str(projected)

    dirty = dict(raw[0])
    dirty["history"] = [{"parts": [{"text": "SHOULD-NOT-LEAK"}]}]
    dirty["metadata"] = dict(dirty["metadata"], secret="SHOULD-NOT-LEAK")
    clean = egress.task_item(dirty)
    assert "SHOULD-NOT-LEAK" not in str(clean)
    assert set(clean) == {"id", "contextId", "status", "metadata", "artifacts", "attempt",
                          "evidenceRefs", "legacy", "updatedAt"}

    legacy_task = {
        "id": "legacy:hermes:one-creator:7",
        "status": {"state": "TASK_STATE_INPUT_REQUIRED"},
        "metadata": {EXTENSION_URI: {
            "schemaVersion": 1, "title": "Legacy Card", "objective": "Unknown legacy objective",
            "projectRef": "project://one-creator", "assignedAgentRef": "agent://hermes",
            "coordinatorRef": None,
            "execution": {"mode": "orchestrated", "backendRef": "infra://hermes-kanban",
                          "nativeRefs": ["kanban://one-creator/7"],
                          "surfaceRef": "hermes-webui://kanban"},
        }},
    }

    class FakeAdapter:
        def legacy_tasks(self, board, project_ref):
            assert board == "one-creator" and project_ref == "project://one-creator"
            return [dict(legacy_task)]

    authority = types.SimpleNamespace(
        projects={"project://one-creator": {"board": "one-creator"}})
    legacy = task_source.legacy(adapter=FakeAdapter(), authority=authority)
    assert len(legacy) == 1 and legacy[0]["_snapshot"]["legacy"] is True
    assert egress.tasks(legacy)[0]["legacy"] is True

    assert snapshot.merge_task_sources(None, None) is None
    assert snapshot.merge_task_sources([], None) == []
    assert snapshot.merge_task_sources(None, []) == []
    assert snapshot.merge_task_sources(raw, legacy)[0]["legacy"] is False

    duplicate_brain = dict(legacy_task)
    duplicate_brain["id"] = "task_authoritative"
    duplicate_brain["_snapshot"] = {
        "legacy": False, "evidenceRefs": [],
        "binding": {"native_ref": "kanban://one-creator/7"},
        "attempt": None,
    }
    duplicate_legacy = dict(legacy_task)
    duplicate_legacy["_snapshot"] = {
        "legacy": True, "evidenceRefs": [], "binding": None, "attempt": None}
    deduped = egress.tasks([duplicate_brain, duplicate_legacy])
    assert [item["id"] for item in deduped] == ["task_authoritative"]

    print("PASS Task snapshot read-only source/egress/legacy/null-empty semantics")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())