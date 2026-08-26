"""Legacy context_json columns remain readable without remaining business meaning."""

import json
import sqlite3
import tempfile
from pathlib import Path

from oc_app.modules.goal.adapters import ObjectDbGoalRepository
from oc_app.modules.goal.domain import Goal
from oc_app.modules.project.adapters import ObjectDbProjectRepository
from oc_app.modules.project.domain import Project
from oc_app.modules.workitem.adapters import ObjectDbWorkItemRepository
from oc_app.modules.workitem.domain import WorkItem
from oc_app.platform.persistence.object_db import connect
from oc_app.tests.check_workitem_model import payload


LEGACY = """
CREATE TABLE goal (slug TEXT PRIMARY KEY, owner_ref TEXT NOT NULL, area TEXT NOT NULL,
 status TEXT NOT NULL, revision INTEGER NOT NULL, created_at TEXT NOT NULL,
 updated_at TEXT NOT NULL, context_json TEXT NOT NULL CHECK(json_valid(context_json)), doc TEXT NOT NULL);
CREATE TABLE project (slug TEXT PRIMARY KEY, owner_ref TEXT NOT NULL, status TEXT NOT NULL,
 exposure TEXT NOT NULL, revision INTEGER NOT NULL, created_at TEXT NOT NULL,
 updated_at TEXT NOT NULL, context_json TEXT NOT NULL CHECK(json_valid(context_json)), doc TEXT NOT NULL);
CREATE TABLE workitem (ref TEXT PRIMARY KEY, id TEXT NOT NULL UNIQUE, project TEXT NOT NULL,
 owner_ref TEXT NOT NULL, status TEXT NOT NULL, board_ref TEXT, root_card_ref TEXT,
 binding_state TEXT, revision INTEGER NOT NULL, created_at TEXT NOT NULL,
 updated_at TEXT NOT NULL, context_json TEXT NOT NULL CHECK(json_valid(context_json)), doc TEXT NOT NULL);
"""


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="oc-context-legacy-") as directory:
        fresh = Path(directory) / "fresh.db"
        with connect(fresh) as connection:
            for table in ("goal", "project", "workitem"):
                assert "context_json" not in {row[1] for row in connection.execute(
                    f"PRAGMA table_info({table})")}

        legacy = Path(directory) / "legacy.db"
        with sqlite3.connect(legacy) as connection:
            connection.executescript(LEGACY)

        goal = Goal(slug="ship", area="product", title="Ship",
                    why="A release gives users a product they can validate.",
                    horizon="2026-Q4", success=["Users can install the release."],
                    owner_ref="principal://founder", revision=1, created_at="t", updated_at="t")
        goals = ObjectDbGoalRepository(legacy)
        goals.save_goal(goal, expected_revision=None)
        assert goals.goal("ship") == goal

        project = Project(slug="one-creator", title="One Creator", category="product",
                          area="product", description="A project used to build the product.",
                          owner_ref="principal://founder", revision=1, created_at="t", updated_at="t")
        projects = ObjectDbProjectRepository(legacy)
        projects.put(project, expected_revision=None)
        assert projects.project("one-creator").slug == "one-creator"

        item = WorkItem.model_validate(payload())
        workitems = ObjectDbWorkItemRepository(legacy)
        workitems.put(item, expected_revision=None)
        with sqlite3.connect(legacy) as connection:
            raw = json.loads(connection.execute(
                "SELECT doc FROM workitem WHERE ref=?", (item.ref,)).fetchone()[0])
            unit = raw.pop("work_unit_ref")
            old_context = {"sources": [{"id": "work-unit", "kind": "work-unit",
                                         "ref": unit, "required": True}]}
            connection.execute("UPDATE workitem SET doc=?, context_json=? WHERE ref=?", (
                json.dumps(raw), json.dumps(old_context), item.ref))
        assert workitems.item(item.ref).work_unit_ref == item.work_unit_ref

    print("oc_app Context migration: fresh schema and legacy context_json compatibility pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
