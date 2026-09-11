"""Legacy Lane migration is explicit and cannot make resources runnable."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from automation.migrate_workspace_runners import report
from oc_app.modules.project.adapters import ObjectDbProjectRepository
from oc_app.modules.project.domain import Project
from oc_app.bootstrap.storage import storage_runtime


NOW = "2026-08-31T00:00:00Z"


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="oc-route-migrate-") as directory:
        path = Path(directory) / "object.db"
        from oc_app.bootstrap.storage import storage_runtime
        storage_runtime(path).initialize()
        ObjectDbProjectRepository(path).put(Project(
            slug="demo", title="Demo", category="lab", area="build",
            description="migration fixture", owner_ref="principal://founder",
            revision=1, created_at=NOW, updated_at=NOW,
        ), expected_revision=None)
        lane = {
            "schema_version": "oc.automation-lane/1", "lane_ref": "beijing-pi",
            "name": "Beijing Pi", "agent_ref": "agent://pi-agent",
            "placement_selector": "beijing", "allowed_projects": ["demo"],
            "status": "enabled", "max_concurrency": 2, "revision": 1,
            "created_by": "founder", "updated_by": "founder",
            "created_at": NOW, "updated_at": NOW,
        }
        with storage_runtime(path).relational.transaction() as connection:
            connection.execute(
                "INSERT INTO automation_lane(lane_ref,status,revision,updated_at,doc) "
                "VALUES(?,?,?,?,?)", ("beijing-pi", "enabled", 1, NOW, json.dumps(lane)),
            )
        arguments = {
            "object_db_path": path,
            "placements_json": json.dumps({"beijing": {
                "provider_host_ref": "host-bj", "workspace": "/srv/demo",
            }}),
            "placement_machines": {"beijing": "machine://beijing-public-host"},
            "default_hand": "pi",
        }
        dry = report(**arguments)
        assert dry["workspaces"][0]["verification"] == "unverified"
        assert dry["runners"][0]["status"] == "disabled"
        applied = report(**arguments, apply=True)
        assert {row["result"] for row in applied["changes"]} == {
            "created-unverified", "created-disabled",
        }
        with storage_runtime(path).relational.read() as connection:
            workspace = json.loads(connection.execute(
                "SELECT doc FROM project_execution_workspace WHERE project='demo'"
            ).fetchone()[0])
            runner = json.loads(connection.execute(
                "SELECT doc FROM automation_runner WHERE runner_ref='beijing-pi'"
            ).fetchone()[0])
        assert workspace["verification"] == "unverified"
        assert runner["status"] == "disabled" and runner["hand"] == "pi"
    print("Workspace/Runner migration: explicit mapping and fail-closed output pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
