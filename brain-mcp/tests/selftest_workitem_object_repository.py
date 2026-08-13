#!/usr/bin/env python3
"""Exercise lossless WorkItem projection through the central Object DB."""

import os
import sys
import tempfile

BRAIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(BRAIN)
for path in (os.path.join(BRAIN, "kernel"), REPO):
    if path not in sys.path:
        sys.path.insert(0, path)

import object_store  # noqa: E402
from object_repository import ObjectRows  # noqa: E402
from workitem.model import workitem_context_config  # noqa: E402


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
            "id": "wi_object_store", "project_ref": "project://public",
            "created_by_ref": "principal://founder", "status": "active",
            "runtime": {"board_ref": "kanban://public/wi_object_store-test",
                        "root_card_ref": None, "binding_state": "pending",
                        "last_error": None},
            "context": workitem_context_config(unit_ref),
            "revision": 1, "created_at": "t0", "updated_at": "t0",
            "title": "Object-backed WorkItem",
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

    print("PASS WorkItem Object DB ContextConfig/runtime/CAS round-trip")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
