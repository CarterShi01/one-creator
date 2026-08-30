import tempfile
from pathlib import Path
from types import SimpleNamespace

from automation.control import (
    AutomationControlActor, AutomationControlApplication, AutomationControlRepository,
)
from oc_app.modules.project.adapters import ObjectDbProjectRepository
from oc_app.modules.project.domain import Project, ProjectWorkspace


class Team:
    @staticmethod
    def hand_descriptors():
        return (SimpleNamespace(name="pi"), SimpleNamespace(name="codex"))

    @staticmethod
    def resolve_assignment(project, assignee):
        if project != "demo" or assignee != "pi-operator":
            raise ValueError("unknown Team assignment")
        return {"profile": {"name": assignee, "hand": "pi",
                            "compatible_harnesses": ["pi"]}}


class Workspaces:
    machine = "machine://beijing"

    def resolve_confirmed(self, project):
        if project != "demo":
            raise KeyError(project)
        return ProjectWorkspace(
            project=project, machine_ref=self.machine, workspace="/srv/demo",
            verification="confirmed", root_fingerprint="a" * 64,
            created_by="principal://founder", updated_by="principal://founder",
            created_at="now", updated_at="now",
        )


def main() -> int:
    with tempfile.TemporaryDirectory() as temp:
        database = Path(temp) / "oc.db"
        ObjectDbProjectRepository(database).put(Project(
            slug="demo", title="Demo", category="lab", area="build",
            description="Automation control test", owner_ref="principal://founder",
            revision=1, created_at="now", updated_at="now",
        ), expected_revision=None)
        identity = {"founder": True}
        workspaces = Workspaces()
        app = AutomationControlApplication(
            AutomationControlRepository(database),
            actor=lambda: AutomationControlActor(
                "principal://founder", founder=identity["founder"],
                allowed_projects=("demo",),
            ),
            project_exists=lambda slug: slug == "demo",
            team=Team(), project_workspaces=workspaces,
            machine_exists=lambda ref: ref in {
                "machine://beijing", "machine://singapore",
            },
            clock=lambda: "2026-08-31T00:00:00Z",
        )
        created = app.create_runner(
            runner_ref="beijing-pi", name="Beijing Pi",
            machine_ref="machine://beijing", hand="pi",
            agent_ref="agent://pi-hy3", status="enabled", max_concurrency=2,
        )
        assert created["runner"]["hand"] == "pi"
        try:
            app.create_runner(
                runner_ref="beijing-pi-2", name="Duplicate Pi",
                machine_ref="machine://beijing", hand="pi",
                agent_ref="agent://pi-other", status="enabled",
            )
        except ValueError as error:
            assert "already has an enabled" in str(error)
        else:
            raise AssertionError("duplicate Machine+Hand Runner was enabled")
        policy = app.set_project_policy(
            project="demo", enabled=True, max_concurrency=3,
        )["policy"]
        assert policy["schema_version"] == "oc.project-automation-policy/2"
        assert "allowed_lane_refs" not in policy and "default_lane_ref" not in policy
        resolved = app.resolve_task_runner("demo", "pi-operator", "pi")
        assert resolved.runner_ref == "beijing-pi"
        assert resolved.workspace.machine_ref == "machine://beijing"
        try:
            app.resolve_task_runner("demo", "pi-operator", "codex")
        except RuntimeError as error:
            assert "no longer matches" in str(error)
        else:
            raise AssertionError("Task Hand mismatch was accepted")
        workspaces.machine = "machine://singapore"
        try:
            app.resolve_task_runner("demo", "pi-operator", "pi")
        except RuntimeError as error:
            assert "no enabled" in str(error)
        else:
            raise AssertionError("Runner on a Machine without the Project was selected")
        identity["founder"] = False
        try:
            app.update_runner("beijing-pi", 1, status="disabled")
        except PermissionError:
            pass
        else:
            raise AssertionError("Project member changed Runner control")
    print("Automation control: Workspace × Hand Runner selection and policy v2 pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
