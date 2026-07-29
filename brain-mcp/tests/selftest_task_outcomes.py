#!/usr/bin/env python3
"""Vendor-free P8 terminal Task receipt regression."""

import json
import os
import sys
import tempfile


HERE = os.path.dirname(os.path.abspath(__file__))
BRAIN = os.path.dirname(HERE)
sys.path.insert(0, BRAIN)
import _paths  # noqa: F401,E402
import records_tools  # noqa: E402
import run_outcomes  # noqa: E402
import task_outcomes  # noqa: E402
import task_reconcile  # noqa: E402
from task_store import EXTENSION_URI, TaskStore  # noqa: E402


def _metadata():
    return {EXTENSION_URI: {
        "schemaVersion": 1,
        "title": "Close Task receipts",
        "objective": "Index terminal Task outcomes without copying content.",
        "projectRef": "project://one-creator",
        "goalRefs": [],
        "successCriteria": ["Task receipt exists"],
        "constraints": ["private constraint must not enter Records"],
        "createdByRef": "principal://founder",
        "assignedAgentRef": "agent://dev-codex",
        "coordinatorRef": None,
        "dependencyTaskRefs": [],
        "execution": {"mode": "self", "backendRef": None, "nativeRefs": [],
                      "surfaceRef": "hand://codex/one-creator"},
    }}


def main():
    root = tempfile.mkdtemp(prefix="oc-task-outcomes-")
    os.environ["OC_RECORDS_ROOT"] = os.path.join(root, "records")
    store = TaskStore(os.path.join(root, "tasks.db"))
    task = store.create(
        "founder",
        {"messageId": "p8-private-message", "role": "ROLE_USER",
         "parts": [{"text": "SHOULD-NOT-ENTER-RECORDS"}]},
        _metadata())
    claim = store.claim(
        task["id"], "agent://dev-codex", "hand://codex", "hand://codex/one-creator",
        task["revision"])
    artifact = {"artifactId": "p8-artifact", "name": "P8 evidence",
                "parts": [{"url": "repo://one-creator/P8"},
                          {"url": "https://example.test/result?token=PRIVATE"}]}
    added = store.add_artifact(
        task["id"], claim["attemptId"], claim["leaseToken"], claim["revision"],
        claim["attemptRevision"], artifact)
    store.complete(
        task["id"], claim["attemptId"], claim["leaseToken"], added["revision"],
        added["attemptRevision"], text="private completion summary")

    first = task_outcomes.sync(store=store)
    second = task_outcomes.sync(store=store)
    listed = records_tools.list_()
    assert first["appended"] == 1 and second["deduped"] == 1
    assert listed["count"] == 1
    record = listed["records"][0]
    assert record["type"] == "task" and record["outcome"] == "completed"
    assert record["target_refs"] == ["task://" + task["id"], "project://one-creator"]
    assert "artifact://%s/p8-artifact" % task["id"] in record["evidence_refs"]
    assert "repo://one-creator/P8" in record["evidence_refs"]
    assert not any("token=" in ref for ref in record["evidence_refs"])
    encoded = json.dumps(record, ensure_ascii=False)
    assert "SHOULD-NOT-ENTER-RECORDS" not in encoded
    assert "private completion summary" not in encoded
    assert "private constraint" not in encoded

    backend = {
        "id": "task_backend_1", "terminalAt": "2026-07-28T12:00:00Z",
        "status": {"state": "TASK_STATE_COMPLETED"},
        "metadata": {EXTENSION_URI: {
            "projectRef": "project://one-creator", "createdByRef": "principal://founder",
            "assignedAgentRef": "agent://hermes",
        }},
        "artifacts": [],
        "_receipt": {"actor": "infra://hermes-kanban", "evidenceRefs": [
            "kanban://one-creator/42/runs/7",
        ]},
    }
    compiled = task_outcomes.compile_task(backend)
    assert compiled["actor"] == "agent://hermes"
    assert "records://run:one-creator:7" in compiled["evidence_refs"]

    run = run_outcomes.compile_run({
        "board": "one-creator", "card_id": 42, "run_id": 7,
        "profile": "hermes", "outcome": "completed", "ended_at": 1785240000,
        "created_by": "oc-task:task_backend_1",
    })
    assert run["target_refs"] == ["task://task_backend_1", "project://one-creator"]

    receipt_calls = []
    reconciled = task_reconcile.reconcile(
        store=store, enabled_backend_refs=[], receipts_enabled=True,
        receipt_sync=lambda **kwargs: (receipt_calls.append(kwargs["store"]), {
            "scanned": 1, "appended": 0, "deduped": 1})[1])
    assert reconciled["ok"] and reconciled["enabled"] is False
    assert receipt_calls == [store]

    failed_receipts = task_reconcile.reconcile(
        store=store, enabled_backend_refs=[], receipts_enabled=True,
        receipt_sync=lambda **_kwargs: (_ for _ in ()).throw(RuntimeError("records down")))
    assert failed_receipts["ok"] is False
    assert "records down" in failed_receipts["receipts"]["error"]
    disabled_receipts = task_reconcile.reconcile(
        store=store, enabled_backend_refs=[], receipts_enabled=False,
        receipt_sync=lambda **_kwargs: (_ for _ in ()).throw(
            AssertionError("disabled receipt writer must not run")))
    assert disabled_receipts["ok"] is True
    assert disabled_receipts["receipts"]["enabled"] is False

    print("PASS P8 terminal Task receipts/artifact refs/run evidence/no-content")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())