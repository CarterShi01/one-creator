import tempfile
from pathlib import Path

from oc_app.modules.project.adapters import ObjectDbProjectRepository, ObjectDbProjectWorkspaceRepository
from oc_app.modules.project.application.workspace import ProjectWorkspaceActor, ProjectWorkspaceApplication
from oc_app.modules.project.domain import Project


def main() -> int:
    with tempfile.TemporaryDirectory() as temp:
        database = Path(temp) / "oc.db"
        projects = ObjectDbProjectRepository(database)
        projects.put(Project(
            slug="demo", title="Demo", category="lab", area="build",
            description="Project workspace test", owner_ref="principal://founder",
            revision=1, created_at="2026-08-31T00:00:00Z",
            updated_at="2026-08-31T00:00:00Z",
        ), expected_revision=None)
        identity = {"founder": True, "allowed": (),
                    "permissions": {"runtime.infrastructure"}}
        app = ProjectWorkspaceApplication(
            ObjectDbProjectWorkspaceRepository(database),
            actor=lambda: ProjectWorkspaceActor(
                "principal://founder", identity["founder"], identity["allowed"],
                frozenset(identity["permissions"]),
            ),
            project_exists=lambda slug: slug == "demo",
            machine_exists=lambda ref: ref in {"machine://beijing", "machine://singapore"},
            clock=lambda: "2026-08-31T00:00:00Z",
            binding_evidence=lambda **evidence: evidence == {
                "project_ref": "project://demo",
                "machine_ref": "machine://beijing",
                "root_fingerprint": "a" * 64,
            },
        )
        created = app.set_workspace(
            project="demo", machine_ref="machine://beijing", workspace="/srv/demo",
        )
        assert created["workspace"]["verification"] == "unverified"
        try:
            app.resolve_confirmed("demo")
        except RuntimeError as error:
            assert "not confirmed" in str(error)
        else:
            raise AssertionError("unverified workspace was dispatched")
        confirmed = app.confirm_workspace(
            project="demo", expected_revision=1, root_fingerprint="a" * 64,
        )["workspace"]
        assert confirmed["verification"] == "confirmed"
        assert app.resolve_confirmed("demo").machine_ref == "machine://beijing"
        moved = app.set_workspace(
            project="demo", machine_ref="machine://singapore", workspace="/srv/demo",
            expected_revision=2,
        )["workspace"]
        assert moved["verification"] == "unverified" and moved["revision"] == 3
        identity.update(founder=False, allowed=("demo",))
        public = app.get_workspace("demo")["workspace"]
        assert public["workspace"] == "/srv/demo" and public["root_fingerprint"] is None
        identity["permissions"].clear()
        try:
            app.set_workspace(
                project="demo", machine_ref="machine://beijing", workspace="/srv/demo",
                expected_revision=3,
            )
        except PermissionError:
            pass
        else:
            raise AssertionError("caller without runtime.infrastructure changed Project workspace")
    print("Project workspace: single placement, confirmation, CAS and redaction pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
