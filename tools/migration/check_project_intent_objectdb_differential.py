#!/usr/bin/env python3
"""Legacy ProjectIntentRows and oc_app repository interoperability."""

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
from project_intent_rows import ProjectIntentRows  # noqa: E402

from oc_app.domains.project_intent.infrastructure import ObjectDbProjectIntentRepository  # noqa: E402


def project_row() -> dict:
    return {"title": "One Creator", "category": "product", "area": "product", "description": "Product.",
            "status": "active", "exposure": "private", "owner_ref": "principal://founder", "revision": 1,
            "created_at": "2026-08-22T00:00:00Z", "updated_at": "2026-08-22T00:00:00Z", "members": [],
            "context": {"version": 1, "environment": {"session_policy": "current", "memory_scopes": ["project"],
            "desk_policy": "explicit-refs", "notebook_policy": "explicit-refs", "inheritance": ["goals"],
            "explicit_refs": []}, "sources": [], "sinks": [], "channels": []}}


def node_row() -> dict:
    return {"schema_version": 1, "protocol": "oc.project-intent/v1", "node_id": "I-ABCDEF123456",
            "project_ref": "project://one-creator", "kind": "intent", "title": "Ship safely", "body": None,
            "state": "proposed", "truth": None, "refinement_mode": "all", "refined_by": [],
            "constrained_by": [], "supported_by": [], "conflicts_with": [], "supersedes": [], "ordinal": 1000,
            "created_by_ref": "principal://founder", "created_at": "2026-08-22T00:00:00Z",
            "updated_at": "2026-08-22T00:00:00Z", "revision": 1}


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="oc-app-project-intent-differential-") as directory:
        path = str(Path(directory) / "oc.db")
        object_store.reset_init_cache()
        ObjectRows("project", path=path).put_row("one-creator", project_row())
        legacy = ProjectIntentRows(path=path)
        ref = "project-intent://one-creator/I-ABCDEF123456"
        legacy.put_row(ref, node_row())
        current = ObjectDbProjectIntentRepository(path)
        loaded = current.node(ref)
        values = loaded.model_dump(mode="json")
        values.update({"title": "Ship safely with evidence", "revision": 2, "updated_at": "2026-08-22T00:01:00Z"})
        assert not current.put(loaded.model_validate(values), expected_revision=1)
        old_reader = legacy.get_row(ref)
        assert old_reader["revision"] == 2 and old_reader["title"] == "Ship safely with evidence"
    print("Project Intent Object DB differential: legacy write/new read/new CAS/legacy read pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
