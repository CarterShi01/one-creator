"""Project list/get/write and members DTO use Authorization as sole authority."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile

from contexture import Principal
from contexture.core.principal import bound

from oc_app.bootstrap.services import ApplicationServices
from oc_app.modules.account.adapters import users
from oc_app.modules.authorization.adapters import (
    LegacyAccountImporter,
    LegacyProjectMembershipImporter,
    SqlAuthorizationRepository,
)
from oc_app.modules.authorization.application import AuthorizationService
from oc_app.modules.project.adapters import ObjectDbProjectRepository
from oc_app.modules.project.domain import Project
from oc_app.tests.account_sql_fixture import account_store, bind


NOW = "2026-10-15T08:00:00+00:00"


def project(slug: str) -> Project:
    return Project.model_validate({
        "slug": slug, "title": slug.title(), "tags": ["category:product"],
        "description": f"Project {slug}.",
        "owner_ref": "principal://alice", "revision": 1,
        "created_at": NOW, "updated_at": NOW,
    })


def check() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-project-access-") as directory:
        path = Path(directory) / "object.db"
        store = account_store(path)
        with bind(store):
            users.ensure_owner("alice")
            assert users.invite_identity("bob", "bob@example.test")["ok"]
            assert users.authenticate_identity(
                "https://identity.example.test", "subject-bob", "bob@example.test",
            )["ok"]
            account_rows = users.list_users()["users"]
        projects = ObjectDbProjectRepository(factory=store.factory)
        projects.put(project("apollo"), expected_revision=None)
        projects.put(project("secret"), expected_revision=None)

        authorization_repository = SqlAuthorizationRepository(factory=store.factory)
        account_importer = LegacyAccountImporter(authorization_repository)
        account_plan = account_importer.plan(
            tenant_id="acme", accounts=account_rows, now=NOW,
        )
        account_importer.apply(
            account_plan, approved_digest=account_plan.source_digest, activated_at=NOW,
        )
        project_importer = LegacyProjectMembershipImporter(authorization_repository)
        project_plan = project_importer.plan(
            tenant_id="acme", accounts=account_rows,
            projects=[row.model_dump(mode="json") for row in projects.projects()],
            now=NOW,
        )
        project_importer.apply(
            project_plan, approved_digest=project_plan.source_digest, applied_at=NOW,
        )
        services = ApplicationServices(
            goal_db_path=path, storage_root=directory, tenant_id="acme",
            authorization_enforced=True,
        )
        bob_secret = authorization_repository.membership(
            "acme", "project://secret", "bob",
        )
        services.authorization_api.set_membership_status(
            tenant_id="acme", scope_ref="project://secret", principal_id="bob",
            status="removed", expected_revision=bob_secret.revision, now=NOW,
        )
        services.authorization_api.assign_scope_role(
            tenant_id="acme", scope_ref="project://apollo", principal_id="bob",
            role="viewer", expected_revision=1, now=NOW,
        )

        with bound(Principal(subject="alice", claims={"account_epoch": 1})):
            apollo_task = services.work_api.create_task("Plan launch", project="apollo")["task"]
            # ADR 0156: a Task without a Project is authorized at tenant scope.
            loose_task = services.work_api.create_task("Sort the inbox")["task"]
            assert loose_task["project"] is None

        with bound(Principal(subject="bob", claims={"account_epoch": 1})):
            listing = services.project_api.list_projects()
            assert [row["slug"] for row in listing["projects"]] == ["apollo"]
            assert "members" not in listing["projects"][0]
            assert services.project_api.get_project("apollo")["slug"] == "apollo"
            for operation in (
                lambda: services.project_api.get_project("secret"),
                lambda: services.project_intent_api.read_graph("secret"),
                lambda: services.project_api.revise_project(
                    slug="apollo", expected_revision=1, title="Denied",
                ),
                lambda: services.work_api.add_comment(
                    "1", "must deny before provider I/O", project="secret",
                ),
                lambda: services.work_api.add_comment(apollo_task["id"], "viewer cannot comment"),
                lambda: services.work_api.update_task(loose_task["id"], title="member cannot edit"),
                lambda: services.work_api.create_task("member cannot create"),
                lambda: services.work_lease_api.set_dispatch_pause(True, project="apollo"),
                lambda: services.project_workspace_api.set_workspace(
                    project="apollo", machine_ref="machine://missing", workspace="/tmp",
                ),
                lambda: services.work_lease_api.claim_task("1", "codex", project="apollo"),
                lambda: services.work_lease_api.claim_task(loose_task["id"], "codex"),
            ):
                try:
                    operation()
                except PermissionError:
                    pass
                else:
                    raise AssertionError("Project access matrix allowed an unauthorized operation")
            # A tenant member reads Tasks without a Project and those of its Projects.
            assert services.work_api.get_task(loose_task["id"])["id"] == loose_task["id"]
            visible = {row["id"] for row in services.work_api.list_tasks()["tasks"]}
            assert visible == {apollo_task["id"], loose_task["id"]}
            assert [row["id"] for row in services.work_api.list_tasks(project="none")["tasks"]] == [
                loose_task["id"]]

        with bind(store):
            assert users.invite_identity("carol", "carol@example.test")["ok"]
            assert users.authenticate_identity(
                "https://identity.example.test", "subject-carol", "carol@example.test",
            )["ok"]
        services.authorization_api.provision_account_principal(
            "acme", "carol", account_role="member", account_status="active", now=NOW,
        )
        with bound(Principal(subject="carol", claims={"account_epoch": 1})):
            assert services.project_api.list_projects()["count"] == 0
        with bound(Principal(subject="alice", claims={"account_epoch": 1})):
            assert services.project_api.list_projects()["count"] == 2
            assert "members" not in services.project_api.get_project("secret")
            added = services.project_access_admin_api.set_member(
                "apollo", "carol", "viewer",
            )["membership"]
            assert added["role"] == "viewer" and added["revision"] == 1
            json.dumps(added)
        with bound(Principal(subject="carol", claims={"account_epoch": 1})):
            assert [row["slug"] for row in services.project_api.list_projects()["projects"]] == ["apollo"]
        with bound(Principal(subject="bob", claims={"account_epoch": 1})):
            try:
                services.project_access_admin_api.set_member("apollo", "carol", "editor", expected_revision=1)
            except PermissionError:
                pass
            else:
                raise AssertionError("a Project viewer administered memberships")


def main() -> int:
    check()
    print("Project access matrix: scoped list/get/write and new-user deny pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
