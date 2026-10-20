import tempfile
import hashlib
from pathlib import Path

from oc_app.modules.project.adapters import ObjectDbProjectRepository, ObjectDbProjectWorkspaceRepository
from oc_app.modules.project.application.workspace import ProjectWorkspaceActor, ProjectWorkspaceApplication
from oc_app.modules.project.domain import Project, ProjectWorkspace, WorkspaceInstance, workspace_ref


def main() -> int:
    with tempfile.TemporaryDirectory() as temp:
        database = Path(temp) / "oc.db"
        from oc_app.bootstrap.storage import storage_runtime
        storage_runtime(database).initialize()
        projects = ObjectDbProjectRepository(database)
        projects.put(Project(
            slug="demo", title="Demo", category="lab", area="build",
            description="Project workspace test", owner_ref="principal://founder",
            revision=1, created_at="2026-08-31T00:00:00Z",
            updated_at="2026-08-31T00:00:00Z",
        ), expected_revision=None)
        projects.put(Project(
            slug="fresh", title="Fresh", category="lab", area="build",
            description="Agent-created project", owner_ref="principal://founder",
            revision=1, created_at="2026-08-31T00:00:00Z",
            updated_at="2026-08-31T00:00:00Z",
        ), expected_revision=None)
        projects.put(Project(
            slug="legacy", title="Legacy", category="lab", area="build",
            description="Pre-binding project", owner_ref="principal://founder",
            revision=1, created_at="2026-08-31T00:00:00Z",
            updated_at="2026-08-31T00:00:00Z",
        ), expected_revision=None)
        identity = {"founder": True, "allowed": ("demo", "fresh", "legacy"),
                    "permissions": {"runtime.infrastructure"}}
        current_time = ["2026-08-31T00:00:00Z"]
        bound_fingerprint = hashlib.sha256("/srv/demo".encode()).hexdigest()
        fresh_fingerprint = hashlib.sha256("/srv/fresh".encode()).hexdigest()
        fresh_dev_fingerprint = hashlib.sha256("/srv/fresh-dev".encode()).hexdigest()
        evidence_applied_at = ["2026-08-30T00:00:00Z"]

        def binding_evidence(**evidence: str) -> dict | None:
            if evidence in ({
                "project_ref": "project://demo", "machine_ref": "machine://beijing",
                "root_fingerprint": bound_fingerprint,
            }, {
                "project_ref": "project://fresh", "machine_ref": "machine://beijing",
                "root_fingerprint": fresh_fingerprint,
            }, {
                "project_ref": "project://fresh", "machine_ref": "machine://beijing",
                "root_fingerprint": fresh_dev_fingerprint,
            }):
                return {"applied_at": evidence_applied_at[0]}
            return None

        app = ProjectWorkspaceApplication(
            ObjectDbProjectWorkspaceRepository(database),
            actor=lambda: ProjectWorkspaceActor(
                "principal://founder", identity["founder"], identity["allowed"],
                frozenset(identity["permissions"]),
            ),
            project_exists=lambda slug: slug in {"demo", "fresh", "legacy"},
            machine_exists=lambda ref: ref in {"machine://beijing", "machine://singapore"},
            clock=lambda: current_time[0],
            binding_evidence=binding_evidence,
            revoke_binding_evidence=lambda **evidence: 1,
            runtime_machine_for_host=lambda principal, host: {
                "beijing-host": "machine://beijing",
            }.get(host),
            runtime_machine_owned=lambda principal, machine: principal == "principal://founder",
        )
        first_binding = app.observe_workspace(
            machine_ref="machine://beijing", workspace="/srv/fresh",
            root_fingerprint=fresh_fingerprint, project="fresh",
        )
        assert first_binding["workspace"]["verification"] == "bound"
        assert first_binding["project_workspace"]["verification"] == "confirmed"
        assert first_binding["route"]["state"] == "selected"
        assert app.resolve_confirmed("fresh").workspace == "/srv/fresh"
        legacy_path = "/srv/legacy"
        legacy_fingerprint = hashlib.sha256(legacy_path.encode()).hexdigest()
        legacy_ref = workspace_ref("machine://beijing", legacy_path)
        app.repository.put(ProjectWorkspace(
            project="legacy", workspace_ref=legacy_ref,
            machine_ref="machine://beijing", workspace=legacy_path,
            verification="confirmed", root_fingerprint=legacy_fingerprint,
            revision=1, created_by="founder", updated_by="founder",
            created_at=current_time[0], updated_at=current_time[0],
        ), expected_revision=None)
        app.repository.put_instance(WorkspaceInstance(
            workspace_ref=legacy_ref, machine_ref="machine://beijing",
            workspace=legacy_path, project="legacy",
            root_fingerprint=legacy_fingerprint, verification="observed",
            lifecycle_state="active", observed_by="oc-agent", revision=1,
            first_seen_at=current_time[0], last_seen_at=current_time[0],
        ), expected_revision=None)
        legacy = app.list_workspace_instances(project="legacy")["workspaces"][0]
        assert legacy["verification"] == "bound" and legacy["eligible"] is True
        assert app.resolve_confirmed("legacy").workspace == legacy_path
        created = app.set_workspace(
            project="demo", machine_ref="machine://beijing", workspace="/srv/demo",
        )
        assert created["workspace"]["verification"] == "unverified"
        first_path = "/srv/other"
        first = app.observe_workspace(
            machine_ref="machine://device-installation", workspace=first_path,
            root_fingerprint=hashlib.sha256(first_path.encode()).hexdigest(),
            provider_host_ref="beijing-host",
        )["workspace"]
        assert first["machine_ref"] == "machine://beijing"
        second_path = "/srv/another"
        app.observe_workspace(
            machine_ref="machine://beijing", workspace=second_path,
            root_fingerprint=hashlib.sha256(second_path.encode()).hexdigest(),
        )
        page = app.list_workspace_instances(machine_ref="machine://beijing", limit=1)
        assert page["count"] == 1 and page["next_cursor"]
        next_page = app.list_workspace_instances(
            machine_ref="machine://beijing", limit=1, cursor=page["next_cursor"],
        )
        assert next_page["count"] == 1
        assert next_page["workspaces"][0]["workspace_ref"] != first["workspace_ref"]
        try:
            app.resolve_confirmed("demo")
        except RuntimeError as error:
            assert "not confirmed" in str(error)
        else:
            raise AssertionError("unverified workspace was dispatched")
        confirmed = app.confirm_workspace(
            project="demo", expected_revision=1, root_fingerprint=bound_fingerprint,
        )["workspace"]
        assert confirmed["verification"] == "confirmed"
        assert confirmed["workspace_ref"].startswith("workspace://")
        assert app.list_workspace_instances(project="demo")["workspaces"][0]["verification"] == "bound"
        assert app.resolve_confirmed("demo").machine_ref == "machine://beijing"
        moved = app.set_workspace(
            project="demo", machine_ref="machine://singapore", workspace="/srv/demo",
            expected_revision=2,
        )["workspace"]
        assert moved["verification"] == "unverified" and moved["revision"] == 3
        selected = app.select_workspace(
            project="demo", workspace_ref=confirmed["workspace_ref"], expected_revision=3,
        )["workspace"]
        assert selected["verification"] == "confirmed"
        assert selected["machine_ref"] == "machine://beijing" and selected["revision"] == 4
        instance = app.list_workspace_instances(project="demo")["workspaces"][0]
        assert instance["availability"] == "available" and instance["eligible"] is True
        current_time[0] = "2026-10-02T00:00:00Z"
        stale = app.list_workspace_instances(project="demo")["workspaces"][0]
        assert stale["availability"] == "stale" and stale["eligible"] is False
        # A later binding never takes the route, but it reports a dead one.
        second_root = app.observe_workspace(
            machine_ref="machine://beijing", workspace="/srv/fresh-dev",
            root_fingerprint=fresh_dev_fingerprint, project="fresh",
        )
        report = second_root["route"]
        assert second_root["project_workspace"] is None
        assert report["state"] == "other-workspace" and report["eligible"] is False
        assert report["availability"] == "stale"
        assert report["proposal"]["arguments"] == {
            "project": "fresh", "workspace_ref": second_root["workspace"]["workspace_ref"],
            "expected_revision": report["revision"],
        }
        assert app.get_workspace("fresh")["workspace"]["workspace"] == "/srv/fresh"
        try:
            app.resolve_confirmed("demo")
        except RuntimeError as error:
            assert "not currently available" in str(error)
        else:
            raise AssertionError("stale workspace remained available to automation")
        identity.update(founder=False, allowed=("demo",))
        public = app.get_workspace("demo")["workspace"]
        assert public["workspace"] == "/srv/demo"
        assert public["root_fingerprint"] == bound_fingerprint
        identity["allowed"] = ()
        assert app.list_workspaces()["workspaces"] == []
        assert all(
            row["project"] is None
            for row in app.list_workspace_instances()["workspaces"]
        )
        try:
            app.get_workspace("demo")
        except PermissionError:
            pass
        else:
            raise AssertionError("non-member read a Project Workspace")
        identity["allowed"] = ("demo",)
        revoked = app.revoke_workspace(
            project="demo", workspace_ref=confirmed["workspace_ref"],
            expected_revision=stale["revision"], reason="machine retired",
        )
        assert revoked["workspace"]["lifecycle_state"] == "revoked"
        assert revoked["workspace"]["availability"] == "revoked"
        assert revoked["retired_project_workspace"] is True
        try:
            app.resolve_confirmed("demo")
        except RuntimeError as error:
            assert "retired" in str(error)
        else:
            raise AssertionError("revoked workspace remained available to automation")
        still_revoked = app.observe_workspace(
            machine_ref="machine://beijing", workspace="/srv/demo",
            root_fingerprint=bound_fingerprint,
        )["workspace"]
        assert still_revoked["lifecycle_state"] == "revoked"
        assert still_revoked["project"] == "demo"
        assert still_revoked["eligible"] is False
        current_time[0] = "2026-10-03T00:00:00Z"
        evidence_applied_at[0] = "2026-10-03T00:00:00Z"
        rebound = app.observe_workspace(
            machine_ref="machine://beijing", workspace="/srv/demo",
            root_fingerprint=bound_fingerprint,
        )["workspace"]
        assert rebound["lifecycle_state"] == "active" and rebound["eligible"] is True
        reselected = app.select_workspace(
            project="demo", workspace_ref=rebound["workspace_ref"], expected_revision=5,
        )["workspace"]
        assert reselected["lifecycle_state"] == "active" and reselected["revision"] == 6
        identity["permissions"].clear()
        try:
            app.set_workspace(
                project="demo", machine_ref="machine://beijing", workspace="/srv/demo",
                expected_revision=4,
            )
        except PermissionError:
            pass
        else:
            raise AssertionError("caller without runtime.infrastructure changed Project workspace")
    print("Project workspace: single placement, confirmation, CAS and redaction pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
