"""Project Tree cutover is reviewed, idempotent, and content preserving."""

from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile
from unittest.mock import patch

from oc_app.bootstrap.project_tree_cutover import ProjectTreeCutover, _legacy_project
from oc_app.hosts.cli.project_tree_cutover import execute
from oc_app.modules.authorization.adapters import SqlAuthorizationRepository
from oc_app.modules.authorization.application import AuthorizationService
from oc_app.modules.project.adapters import ObjectDbProjectRepository
from oc_app.tests.content_fixture import content_fixture


NOW = "2026-10-20T12:00:00Z"


class Principals:
    def principal_status(self, principal_id: str) -> str | None:
        return "active" if principal_id in {"alice", "bob"} else None


def _seed_legacy(factory) -> None:
    legacy = {
        "title": "Application", "category": "product", "area": "product",
        "goals": ["ship"], "division": "engineering",
        "description": "Build the application.",
    }
    with factory.transaction() as connection:
        connection.execute(
            "INSERT INTO area(slug,owner_ref,status,revision,created_at,updated_at,doc) "
            "VALUES(?,?,?,?,?,?,?)",
            ("product", "principal://founder", "active", 1, NOW, NOW, json.dumps({
                "title": "Product", "why": "Build useful products.", "budget": 100,
                "standard": "Used weekly.", "objects": ["Product"],
            }, sort_keys=True)),
        )
        connection.execute(
            "INSERT INTO goal(slug,owner_ref,area,status,revision,created_at,updated_at,doc) "
            "VALUES(?,?,?,?,?,?,?,?)",
            ("ship", "principal://founder", "product", "active", 1, NOW, NOW,
             json.dumps({
                 "title": "Ship", "why": "Put the product in users' hands.",
                 "horizon": "2026-Q4", "success": ["A user completes onboarding."],
             }, sort_keys=True)),
        )
        connection.execute(
            "INSERT INTO focus(id,owner_ref,revision,created_at,updated_at,doc) "
            "VALUES(?,?,?,?,?,?)",
            ("current", "principal://founder", 1, NOW, NOW, json.dumps({
                "main_thread": "Ship the application.",
                "week_top": ["Complete Project Tree cutover."],
                "not_doing": ["Add tag automation."],
            }, sort_keys=True)),
        )
        connection.execute(
            "INSERT INTO project(slug,owner_ref,status,exposure,revision,created_at,updated_at,doc) "
            "VALUES(?,?,?,?,?,?,?,?)",
            ("app", "principal://founder", "active", "private", 3, NOW, NOW,
             json.dumps(legacy, sort_keys=True)),
        )
        connection.execute(
            "INSERT INTO project_member(project,principal_ref) VALUES(?,?)",
            ("app", "principal://founder"),
        )


def main() -> int:
    converted, legacy = _legacy_project({
        "slug": "typed", "title": "Typed", "parent": None,
        "tags": ["goal", "goal:ship"],
        "description": "A temporarily tag-encoded Project Type.",
        "owner_ref": "principal://founder", "status": "active",
        "exposure": "private", "revision": 1,
        "created_at": NOW, "updated_at": NOW,
    })
    assert legacy and converted.types == ["goal"]
    assert converted.tags == ["goal:ship"]
    with (tempfile.TemporaryDirectory(prefix="oc-project-tree-cutover-") as directory,
          content_fixture(directory) as content):
        from oc_app.bootstrap.storage import storage_runtime
        database = Path(directory) / "oc.db"
        runtime = storage_runtime(database)
        runtime.initialize()
        _seed_legacy(runtime.relational)
        authorization_repository = SqlAuthorizationRepository(factory=runtime.relational)
        authorization = AuthorizationService(
            repository=authorization_repository, principals=Principals(),
        )
        authorization.bootstrap_owner_tenant("oc", "alice", now=NOW)
        authorization.onboard_principal("oc", "bob", now=NOW)
        authorization.create_project_scope("oc", "app", "alice", now=NOW)
        authorization.assign_scope_role(
            tenant_id="oc", scope_ref="project://app", principal_id="bob",
            role="editor", now=NOW,
        )
        for branch in (
            "content/desk", "content/memory/global",
            "content/memory/projects", "content/goals",
        ):
            content.store.mkdir(branch)
        content.store.write("content/goals/ship/context/decision.md", b"# Decision\n\nShip now.\n")
        content.store.write("content/memory/global/MEMORY.md", b"Remember this.\n")
        content.store.write("content/desk/archive/raw.bin", b"\x00\xfflegacy-desk")
        content.store.write(
            "content/desk/projects/app/documents/design/system.md", b"# Legacy design\n",
        )
        content.store.write(
            "content/memory/projects/app/memory.md", b"Legacy project memory.\n",
        )
        content.store.write(
            "content/memory/projects/app/tasks/42/context/evidence.bin",
            b"\x00\xfftask-evidence",
        )

        cutover = ProjectTreeCutover(
            runtime.relational, content=content.store,
            authorization=authorization_repository, tenant_id="oc",
            clock=lambda: "2026-10-20T13:00:00Z",
        )
        plan = cutover.plan()
        assert not plan.blockers
        assert plan.counts == {
            "areas": 1, "goals": 1, "focus": 1, "projects_before": 1,
            "desk_resources": 1, "projects_after": 5, "legacy_projects": 1,
            "legacy_project_documents": 1, "legacy_project_memory": 1,
            "legacy_task_resources": 1, "resources": 10,
            "access_projects": 4, "access_memberships": 7,
        }
        try:
            cutover.apply(plan, approved_digest="unreviewed")
        except ValueError as error:
            assert "exact approved digest" in str(error)
        else:
            raise AssertionError("unreviewed Project Tree plan was applied")

        receipt = cutover.apply(plan, approved_digest=plan.approved_digest)
        assert receipt["status"] == "active"
        verified = cutover.verify(plan)
        assert verified["status"] == "equivalent"

        projects = ObjectDbProjectRepository(factory=runtime.relational)
        assert [row.slug for row in projects.projects()] == ["app", "focus", "memory", "product", "ship"]
        app = projects.project("app")
        assert app.parent == "product" and app.revision == 3
        assert app.types == []
        assert app.tags == ["category:product", "division:engineering", "goal:ship"]
        assert projects.project("product").types == ["area"]
        assert projects.project("ship").parent == "product"
        assert projects.project("ship").types == ["goal"]
        assert projects.project("ship").tags == ["source:goal", "state:active"]
        assert projects.project("memory").tags == [
            "knowledge", "memory", "source:desk", "source:memory",
        ]
        assert projects.project("focus").tags == ["focus", "source:focus"]
        assert authorization.visible_project_ids("alice", "oc") == (
            "app", "focus", "memory", "product", "ship",
        )
        assert authorization.visible_project_ids("bob", "oc") == (
            "app", "focus", "product", "ship",
        )
        assert content.store.read(
            "content/projects/ship/resources/goal-context/decision.md",
            byte_budget=1024,
        )["data"] == b"# Decision\n\nShip now.\n"
        assert b"## Success" in content.store.read(
            "content/projects/ship/resources/overview.md", byte_budget=4096,
        )["data"]
        assert b"Remember this." in content.store.read(
            "content/projects/memory/resources/global/MEMORY.md", byte_budget=4096,
        )["data"]
        assert content.store.read(
            "content/projects/memory/resources/desk/archive/raw.bin", byte_budget=4096,
        )["data"] == b"\x00\xfflegacy-desk"
        assert content.store.read(
            "content/projects/app/documents/design/system.md", byte_budget=4096,
        )["data"] == b"# Legacy design\n"
        assert b"Legacy project memory." in content.store.read(
            "content/projects/app/resources/memory/memory.md", byte_budget=4096,
        )["data"]
        assert content.store.read(
            "content/projects/app/work/tasks/42/context/evidence.bin", byte_budget=4096,
        )["data"] == b"\x00\xfftask-evidence"
        focus = json.loads(content.store.read(
            "content/projects/focus/resources/focus.json", byte_budget=4096,
        )["data"])
        assert focus["main_thread"] == "Ship the application."

        with runtime.relational.read() as connection:
            assert connection.execute("SELECT COUNT(*) FROM area").fetchone()[0] == 1
            assert connection.execute("SELECT COUNT(*) FROM goal").fetchone()[0] == 1
            assert connection.execute("SELECT COUNT(*) FROM project_member").fetchone()[0] == 1

        repeated = cutover.plan()
        assert repeated.approved_digest == plan.approved_digest
        cutover.apply(repeated, approved_digest=repeated.approved_digest)
        cutover.verify(repeated)
        assert cutover.status()["status"] == "active"
        config = content.store.config
        environment = {
            "OC_CONTENT_PROVIDER": "openviking",
            "OC_OPENVIKING_URL": config.endpoint,
            "OC_OPENVIKING_API_KEY": config.api_key,
            "OC_OPENVIKING_ROOT_URI": config.root_uri,
            "OC_OPENVIKING_COORDINATION_DIR": str(config.coordination_dir),
        }
        with patch.dict(os.environ, environment, clear=False):
            assert execute(
                "status", database=str(database), tenant_id="oc",
            )["status"] == "active"
            assert execute(
                "verify", database=str(database), tenant_id="oc",
            )["status"] == "equivalent"

    print("Project Tree cutover: reviewed plan, metadata/content parity, and idempotence pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
