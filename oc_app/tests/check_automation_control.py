import tempfile
from pathlib import Path
from types import SimpleNamespace
from typing import ClassVar

from automation.control import (
    AutomationControlActor,
    AutomationControlApplication,
    AutomationControlRepository,
)
from oc_app.modules.project.adapters import ObjectDbProjectRepository
from oc_app.modules.project.domain import Project, ProjectWorkspace


class Team:
    profiles: ClassVar[dict[str, dict[str, object]]] = {
        "pi-operator": {
            "name": "pi-operator", "hand": "pi",
            "compatible_harnesses": ["pi"],
        },
        "pi-vscode-operator": {
            "name": "pi-vscode-operator", "hand": "pi",
            "compatible_harnesses": ["pi"],
        },
        "codex-operator": {
            "name": "codex-operator", "hand": "codex",
            "compatible_harnesses": ["codex"],
        },
    }

    @staticmethod
    def hand_descriptors():
        return (
            SimpleNamespace(name="pi", harnesses=("pi",)),
            SimpleNamespace(name="codex", harnesses=("codex",)),
        )

    @staticmethod
    def resolve_assignment(project, assignee):
        if project != "demo" or assignee not in Team.profiles:
            raise ValueError("unknown Team assignment")
        return {"profile": Team.profiles[assignee]}

    @staticmethod
    def get_role(name):
        if name not in Team.profiles:
            raise KeyError(name)
        return Team.profiles[name]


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
        from oc_app.bootstrap.storage import storage_runtime
        storage_runtime(database).initialize()
        ObjectDbProjectRepository(database).put(Project(
            slug="demo", title="Demo", tags=["category:lab"],
            description="Automation control test", owner_ref="principal://founder",
            revision=1, created_at="now", updated_at="now",
        ), expected_revision=None)
        identity = {"founder": True, "permissions": {"automation.manage"}}
        workspaces = Workspaces()
        app = AutomationControlApplication(
            AutomationControlRepository(database),
            actor=lambda: AutomationControlActor(
                "principal://founder", founder=identity["founder"],
                allowed_projects=("demo",),
                permissions=frozenset(identity["permissions"]),
            ),
            project_exists=lambda slug: slug == "demo",
            team=Team(), project_workspaces=workspaces,
            machine_exists=lambda ref: ref in {
                "machine://beijing", "machine://singapore",
            },
            agent_resolver=lambda ref: {
                "agent://pi-hy3": {"ref": "pi-hy3", "harness": "pi"},
                "agent://pi-other": {"ref": "pi-other", "harness": "pi"},
                "agent://codex-only": {"ref": "codex-only", "harness": "codex"},
            }[ref],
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
        vscode = app.create_runner(
            runner_ref="beijing-pi-vscode", name="Beijing Pi VS Code",
            machine_ref="machine://beijing", hand="pi",
            profile="pi-vscode-operator", agent_ref="agent://pi-other",
            status="enabled",
        )["runner"]
        assert vscode["profile"] == "pi-vscode-operator"
        try:
            app.create_runner(
                runner_ref="beijing-pi-vscode-2", name="Duplicate VS Code",
                machine_ref="machine://beijing", hand="pi",
                profile="pi-vscode-operator", agent_ref="agent://pi-hy3",
                status="enabled",
            )
        except ValueError as error:
            assert "Profile 'pi-vscode-operator'" in str(error)
        else:
            raise AssertionError("duplicate Machine+Hand+Profile Runner was enabled")
        try:
            app.create_runner(
                runner_ref="wrong-profile-hand", name="Wrong Profile Hand",
                machine_ref="machine://beijing", hand="pi",
                profile="codex-operator", agent_ref="agent://pi-hy3",
            )
        except ValueError as error:
            assert "uses Hand 'codex', not 'pi'" in str(error)
        else:
            raise AssertionError("Profile bound to a different Hand was accepted")
        incompatible = app.create_runner(
            runner_ref="singapore-pi", name="Singapore Pi",
            machine_ref="machine://singapore", hand="pi",
            agent_ref="agent://codex-only", status="disabled",
        )["runner"]
        try:
            app.update_runner(
                "singapore-pi", incompatible["revision"], status="enabled",
            )
        except ValueError as error:
            assert "cannot execute Team Hand" in str(error)
        else:
            raise AssertionError("Runner enabled an Agent with an incompatible harness")
        app.agent_resolver = None
        unavailable = app.create_runner(
            runner_ref="beijing-codex", name="Beijing Codex",
            machine_ref="machine://beijing", hand="codex",
            agent_ref="agent://codex-only", status="disabled",
        )["runner"]
        try:
            app.update_runner(
                "beijing-codex", unavailable["revision"], status="enabled",
            )
        except RuntimeError as error:
            assert "validation is unavailable" in str(error)
        else:
            raise AssertionError("Runner enabled while live Agent validation was unavailable")
        app.agent_resolver = lambda ref: {
            "agent://pi-hy3": {"ref": "pi-hy3", "harness": "pi"},
            "agent://pi-other": {"ref": "pi-other", "harness": "pi"},
            "agent://codex-only": {"ref": "codex-only", "harness": "codex"},
        }[ref]
        codex = app.update_runner(
            "beijing-codex", unavailable["revision"], status="enabled",
        )["runner"]
        assert codex["status"] == "enabled"
        policy = app.set_project_policy(
            project="demo", enabled=True, max_concurrency=3,
            default_runner_ref="beijing-pi",
        )["policy"]
        assert policy["schema_version"] == "oc.project-automation-policy/2"
        assert policy["default_runner_ref"] == "beijing-pi"
        assert "allowed_lane_refs" not in policy and "default_lane_ref" not in policy
        direct = app.resolve_task_runner("demo", None, None)
        assert direct.runner_ref == "beijing-pi" and direct.assignee is None
        resolved = app.resolve_task_runner("demo", "pi-operator", "pi")
        assert resolved.runner_ref == "beijing-pi"
        assert resolved.workspace.machine_ref == "machine://beijing"
        vscode_resolved = app.resolve_task_runner(
            "demo", "pi-vscode-operator", "pi",
        )
        assert vscode_resolved.runner_ref == "beijing-pi-vscode"
        assert vscode_resolved.runner.agent_ref == "agent://pi-other"
        # An explicit Task Hand selects that Hand's unique Runner even when the
        # Project default points at another Hand. The default is only the route
        # for Tasks without an explicit Hand.
        codex_resolved = app.resolve_task_runner(
            "demo", "codex-operator", "codex",
        )
        assert codex_resolved.runner_ref == "beijing-codex"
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
            assert "no enabled 'pi' execution slot" in str(error)
        else:
            raise AssertionError("Runner on a Machine without the Project was selected")
        identity["founder"] = False
        identity["permissions"].clear()
        try:
            app.update_runner("beijing-pi", 1, status="disabled")
        except PermissionError:
            pass
        else:
            raise AssertionError("caller without automation.manage changed Runner control")
    print("Automation control: Workspace × Hand Runner selection and policy v2 pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
