#!/usr/bin/env python3
"""Legacy ObjectRows and oc_app WorkItem repository interoperability.

The Object DB is the shared truth authority for this migration.  This check
proves the important direction: an existing Catalog-side writer can create a
WorkItem; oc_app can decode it, perform a CAS replacement, and the old reader
sees the exact revised aggregate (including the persisted tool policy).
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path


REPO = Path(__file__).resolve().parents[2]
for candidate in (str(REPO / "brain-mcp" / "kernel"), str(REPO)):
    if candidate not in sys.path:
        sys.path.insert(0, candidate)

import object_store  # noqa: E402
from object_repository import ObjectRows  # noqa: E402

from oc_app.domains.workitem.infrastructure import ObjectDbWorkItemRepository  # noqa: E402


def project_row() -> dict:
    return {
        "title": "One Creator", "category": "product", "area": "product",
        "description": "A product for creating and operating projects.",
        "status": "active", "exposure": "private", "owner_ref": "principal://founder",
        "revision": 1, "created_at": "2026-08-22T00:00:00Z", "updated_at": "2026-08-22T00:00:00Z",
        "members": [], "context": {"version": 1, "environment": {"session_policy": "current",
        "memory_scopes": ["project"], "desk_policy": "explicit-refs", "notebook_policy": "explicit-refs",
        "inheritance": ["goals"], "explicit_refs": []}, "sources": [], "sinks": [], "channels": []},
    }


def workitem_row() -> dict:
    return {
        "schema_version": 1, "id": "wi_ship-release", "project_ref": "project://one-creator",
        "title": "Ship release", "objective": "Ship a release users can install.",
        "goal_refs": [], "success_criteria": ["Users install the release."], "constraints": [], "ask": None,
        "ledger": [], "labels": {"kind": "feature", "intent": "build", "source": "founder",
        "impact": "medium", "urgency": "normal", "risk": "low", "horizon": "this-week", "tags": []},
        "context": {"version": 1, "environment": {"session_policy": "current", "memory_scopes": [],
        "desk_policy": "explicit-refs", "notebook_policy": "explicit-refs", "inheritance": [], "explicit_refs": []},
        "sources": [{"id": "work-unit", "kind": "work-unit",
        "ref": "work://one-creator/wi_ship-release-ship-release", "required": True}], "sinks": [], "channels": []},
        "execution_policy": {"coordinator_role_ref": None, "required_role_refs": [], "allowed_role_refs": [],
        "preferred_hand_refs": [], "allowed_hand_refs": [], "workflow_ref": None,
        "tool_policy": {"version": 1, "filesystem": "workspace-write", "shell": True, "network": False,
        "derived_from": {"autonomy": "mode-a", "risk": "low", "intent": "build", "kind": "feature"}}},
        "runtime": {"board_ref": "kanban://one-creator/wi_ship-release-ship-release", "root_card_ref": None,
        "binding_state": "pending", "last_error": None}, "artifact_index_ref": None, "planner_ref": None,
        "autonomy": "mode-a", "status": "active", "created_by_ref": "principal://founder",
        "created_at": "2026-08-22T00:00:00Z", "updated_at": "2026-08-22T00:00:00Z", "revision": 1,
    }


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="oc-app-workitem-differential-") as directory:
        path = str(Path(directory) / "oc.db")
        object_store.reset_init_cache()
        ObjectRows("project", path=path).put_row("one-creator", project_row())
        legacy = ObjectRows("workitem", path=path)
        ref = "workitem://one-creator/wi_ship-release"
        legacy.put_row(ref, workitem_row())
        current = ObjectDbWorkItemRepository(path)
        loaded = current.item(ref)
        assert loaded.execution_policy.tool_policy is not None
        assert loaded.execution_policy.tool_policy.filesystem == "workspace-write"
        values = loaded.model_dump(mode="json")
        values.update({"revision": 2, "updated_at": "2026-08-22T00:01:00Z", "title": "Ship a verified release"})
        assert not current.put(loaded.model_validate(values), expected_revision=1)
        old_reader = legacy.get_row(ref)
        assert old_reader["revision"] == 2 and old_reader["title"] == "Ship a verified release"
        assert old_reader["execution_policy"]["tool_policy"]["filesystem"] == "workspace-write"
    print("WorkItem Object DB differential: legacy write/new read/new CAS/legacy read pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
