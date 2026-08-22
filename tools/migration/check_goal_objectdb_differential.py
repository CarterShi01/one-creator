#!/usr/bin/env python3
"""Prove Goal rows remain mutually readable across legacy and ``oc_app`` repos.

The check intentionally uses the legacy ObjectRows writer and reader on one
temporary central DB.  It is a storage compatibility proof, never a production
shadow write.
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path


REPO = Path(__file__).resolve().parents[2]
BRAIN = REPO / "brain-mcp"
for candidate in (str(BRAIN / "kernel"), str(REPO)):
    if candidate not in sys.path:
        sys.path.insert(0, candidate)

import object_store  # noqa: E402
from object_repository import ObjectRows  # noqa: E402

from oc_app.domains.goal.infrastructure import ObjectDbGoalRepository  # noqa: E402


def _area() -> dict:
    return {
        "slug": "product", "title": "Product",
        "why": "The product must work for people outside the team.", "budget": 100,
        "standard": "Someone outside the team used it this week.", "status": "active",
        "objects": ["Note"], "owner_ref": "principal://founder", "revision": 1,
        "created_at": "2026-08-22T00:00:00Z", "updated_at": "2026-08-22T00:00:00Z",
    }


def _goal() -> dict:
    return {
        "slug": "ship-release", "area": "product", "title": "Ship release",
        "why": "A release lets outside users validate the product.", "horizon": "2026-Q4",
        "success": ["Outside users install the release without live help."], "status": "active",
        "context": {"version": 1, "environment": {"session_policy": "current", "memory_scopes": ["project"],
                    "desk_policy": "none", "notebook_policy": "none", "inheritance": ["project", "goals", "workitem"],
                    "explicit_refs": []}, "sources": [], "sinks": [], "channels": []},
        "owner_ref": "principal://founder", "revision": 1,
        "created_at": "2026-08-22T00:00:00Z", "updated_at": "2026-08-22T00:00:00Z",
    }


def _focus() -> dict:
    return {"main_thread": "Ship the release.", "week_top": ["Publish install steps"],
            "not_doing": ["A rewrite"], "owner_ref": "principal://founder", "revision": 1,
            "created_at": "2026-08-22T00:00:00Z", "updated_at": "2026-08-22T00:00:00Z"}


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="oc-app-goal-differential-") as directory:
        path = os.fspath(Path(directory) / "oc.db")
        object_store.reset_init_cache()
        legacy_area, legacy_goal, legacy_focus = ObjectRows("area", path=path), ObjectRows("goal", path=path), ObjectRows("focus", path=path)
        legacy_area.put_row("product", _area())
        legacy_goal.put_row("ship-release", _goal())
        legacy_focus.put_row("current", _focus())

        current = ObjectDbGoalRepository(path)
        assert current.area("product").model_dump(mode="json") == legacy_area.get_row("product")
        assert current.goal("ship-release").model_dump(mode="json") == legacy_goal.get_row("ship-release")
        expected_focus = legacy_focus.get_row("current")
        expected_focus.pop("id")
        assert current.focus().model_dump(mode="json") == expected_focus

        revised, created = current.upsert_goal(
            slug="ship-release", why="Outside users need a release they can validate.", expected_revision=1,
        )
        assert not created and revised.revision == 2
        legacy_seen = legacy_goal.get_row("ship-release")
        assert legacy_seen["revision"] == 2
        assert legacy_seen["why"] == revised.why
        assert legacy_seen["context"]["environment"]["inheritance"] == ["project", "goals", "workitem"]
    print("Goal Object DB differential: legacy write/new read/new CAS/legacy read pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
