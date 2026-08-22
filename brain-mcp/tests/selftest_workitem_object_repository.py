#!/usr/bin/env python3
"""Exercise lossless WorkItem projection through the central Object DB."""

import os
import sys
import tempfile

BRAIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(BRAIN)
for path in (BRAIN, os.path.join(BRAIN, "kernel"),
             os.path.join(BRAIN, "domains", "work"), REPO):
    if path not in sys.path:
        sys.path.insert(0, path)

import object_store  # noqa: E402
from object_repository import ObjectRows  # noqa: E402
from workitem_object_store import WorkItemObjectStore  # noqa: E402
from workitem_errors import WorkItemConflict, WorkItemNotFound  # noqa: E402
from workitem_service import WorkItemService  # noqa: E402
from oc_app.domains.workitem.models import default_workitem_context  # noqa: E402


def main():
    with tempfile.TemporaryDirectory() as temporary:
        path = os.path.join(temporary, "oc.db")
        object_store.reset_init_cache()
        projects = ObjectRows("project", path=path)
        projects.put_row("public", {
            "owner_ref": "principal://founder", "status": "active",
            "exposure": "public", "revision": 1, "created_at": "t0",
            "updated_at": "t0", "title": "Public", "members": [],
            "context": {"version": 1, "environment": {
                "session_policy": "current", "memory_scopes": [],
                "desk_policy": "none", "notebook_policy": "none",
                "inheritance": [], "explicit_refs": []},
                "sources": [], "sinks": [], "channels": []},
        })

        rows = ObjectRows("workitem", path=path)
        ref = "workitem://public/wi_object_store"
        unit_ref = "work://public/wi_object_store-test"
        rows.put_row(ref, {
            "schema_version": 1, "id": "wi_object_store",
            "project_ref": "project://public", "title": "Object-backed WorkItem",
            "objective": "Prove the central WorkItem store contract.",
            "goal_refs": [], "success_criteria": ["Central round-trip passes"],
            "constraints": [], "ask": None, "ledger": [],
            "labels": {"kind": "feature", "intent": "build", "source": "founder",
                       "impact": "medium", "urgency": "normal", "risk": "low",
                       "horizon": "this-week", "tags": ["context"]},
            "runtime": {"board_ref": "kanban://public/wi_object_store-test",
                        "root_card_ref": None, "binding_state": "pending",
                        "last_error": None},
            "context": default_workitem_context(unit_ref),
            "execution_policy": {"coordinator_role_ref": None,
                                 "required_role_refs": [], "allowed_role_refs": [],
                                 "preferred_hand_refs": [], "allowed_hand_refs": [],
                                 "workflow_ref": None},
            "artifact_index_ref": None, "autonomy": None,
            "created_by_ref": "principal://founder", "planner_ref": None,
            "status": "active",
            "revision": 1, "created_at": "t0", "updated_at": "t0",
        })

        restored = rows.get_row(ref)
        assert restored["ref"] == ref
        assert restored["project_ref"] == "project://public"
        assert restored["context"]["sources"][0]["ref"] == unit_ref
        assert restored["runtime"] == {
            "board_ref": "kanban://public/wi_object_store-test",
            "root_card_ref": None, "binding_state": "pending", "last_error": None,
        }
        changed = dict(restored, revision=2, title="Changed", updated_at="t1")
        rows.put_row(ref, changed, expected=1)
        assert rows.get_row(ref)["title"] == "Changed"
        assert rows.get_row(ref)["revision"] == 2

        store = WorkItemObjectStore(path=path)
        assert isinstance(WorkItemService(store=store).store, WorkItemObjectStore)
        assert store.get(ref)["title"] == "Changed"
        assert store.get_by_id("wi_object_store")["project_ref"] == "project://public"
        assert store.list("project://public", status="active")["items"][0]["id"] == \
            "wi_object_store"
        replacement = dict(store.get(ref), revision=3, title="Service contract", updated_at="t2")
        store.replace(ref, replacement, 2)
        assert store.get(ref)["revision"] == 3
        try:
            store.create(replacement)
        except WorkItemConflict:
            pass
        else:
            raise AssertionError("duplicate central WorkItem must conflict")
        try:
            store.get("workitem://public/wi_missing")
        except WorkItemNotFound:
            pass
        else:
            raise AssertionError("missing central WorkItem must fail closed")

    print("PASS WorkItem Object DB ContextConfig/runtime/CAS round-trip")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
