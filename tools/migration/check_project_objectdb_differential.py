#!/usr/bin/env python3
"""Legacy Project ObjectRows and oc_app Project repository interoperability."""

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

from oc_app.domains.project.infrastructure import ObjectDbProjectRepository  # noqa: E402


def row() -> dict:
    return {
        "slug": "one-creator", "title": "One Creator", "category": "product", "area": "product",
        "description": "A product for creating and operating projects.", "status": "active", "exposure": "private",
        "owner_ref": "principal://founder", "revision": 1, "created_at": "2026-08-22T00:00:00Z",
        "updated_at": "2026-08-22T00:00:00Z", "members": ["partner", "founder"],
        "context": {"version": 1, "environment": {"session_policy": "current", "memory_scopes": ["project"],
                    "desk_policy": "explicit-refs", "notebook_policy": "explicit-refs", "inheritance": ["goals"],
                    "explicit_refs": []}, "sources": [], "sinks": [], "channels": []},
    }


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="oc-app-project-differential-") as directory:
        path = str(Path(directory) / "oc.db")
        object_store.reset_init_cache()
        legacy = ObjectRows("project", path=path)
        legacy.put_row("one-creator", row())
        current = ObjectDbProjectRepository(path)
        loaded = current.project("one-creator")
        assert loaded.members == ["founder", "partner"]
        assert loaded.components.has("workitem")  # absent legacy field means no narrowing
        values = loaded.model_dump(mode="json")
        values.update(current.next_revision(loaded))
        values["description"] = "A revised product for creating and operating projects."
        assert not current.put(loaded.model_validate(values), expected_revision=1)
        legacy_seen = legacy.get_row("one-creator")
        assert legacy_seen["revision"] == 2 and legacy_seen["members"] == ["founder", "partner"]
        assert legacy_seen["description"].startswith("A revised")
    print("Project Object DB differential: legacy write/new read/new CAS/legacy read pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
