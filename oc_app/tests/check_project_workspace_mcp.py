"""Project Workspace MCP tools delegate to the same application services as Cockpit."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

from contexture.core.model.system_api import SystemAPI
from contexture.server.application import compile_parts

from oc_app.capabilities.project import ProjectRole


class WorkspaceAPI:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict]] = []

    def list_workspace_instances(self, **query):
        self.calls.append(("list_workspace_instances", query))
        return {"count": 1, "next_cursor": None, "workspaces": [{
            "workspace_ref": "workspace://demo", "project": "demo",
            "verification": "bound", "lifecycle_state": "active",
            "availability": "available", "eligible": True,
        }]}

    def select_workspace(self, **command):
        self.calls.append(("select_workspace", command))
        return {"created": True, "workspace": {"project": command["project"]}}


class RuntimeAPI:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict]] = []

    def revoke_project_workspace(self, **command):
        self.calls.append(("revoke_project_workspace", command))
        return {"changed": True, "automation_disabled": True}


class ProjectAPI:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict]] = []

    def create_project_with_binding(self, **command):
        self.calls.append(("create_project_with_binding", command))
        return {"created": True, "slug": command["slug"],
                "binding": {"ticket": "opaque"}}

    def revise_project(self, **command):
        self.calls.append(("revise_project", command))
        return {"created": False, "slug": command["slug"], "revision": 2}


async def check() -> None:
    workspace = WorkspaceAPI()
    runtime = RuntimeAPI()
    project = ProjectAPI()
    channels = SimpleNamespace(
        project_api=project, project_workspace_api=workspace,
        runtime_center_api=runtime,
    )
    api = SystemAPI(compile_parts(
        name="project-workspace-mcp", roots=(ProjectRole,), channels=channels,
    ).disclosure)

    created = await api.invoke("project/create-project", {
        "slug": "demo", "title": "Demo", "area": "product",
        "root_fingerprint": "a" * 64, "machine_ref": "machine://workstation",
        "target_id": "codex", "expected_state_digest": "b" * 64,
        "request_digest": "c" * 64,
    })
    assert created["binding"]["ticket"] == "opaque"
    assert project.calls[-1][0] == "create_project_with_binding"
    assert project.calls[-1][1]["root_fingerprint"] == "a" * 64

    revised = await api.invoke("project/update-project", {
        "slug": "demo", "title": "Revised", "expected_revision": 1,
    })
    assert revised["revision"] == 2
    assert project.calls[-1] == ("revise_project", {
        "slug": "demo", "expected_revision": 1, "description": None,
        "title": "Revised", "category": None, "area": None,
        "division": None, "goals": None, "members": None,
    })

    listed = await api.invoke_read_only(
        "project/list-project-workspaces", {"project": "demo", "limit": 25},
    )
    assert listed["workspaces"][0]["eligible"] is True
    assert workspace.calls[-1] == (
        "list_workspace_instances", {"project": "demo", "cursor": None, "limit": 25},
    )

    selected = await api.invoke("project/select-project-workspace", {
        "project": "demo", "workspace_ref": "workspace://demo",
        "expected_revision": 3,
    })
    assert selected["workspace"]["project"] == "demo"
    assert workspace.calls[-1] == ("select_workspace", {
        "project": "demo", "workspace_ref": "workspace://demo",
        "expected_revision": 3,
    })

    revoked = await api.invoke("project/revoke-project-workspace", {
        "project": "demo", "workspace_ref": "workspace://demo",
        "expected_revision": 4, "reason": "machine retired",
    })
    assert revoked == {"changed": True, "automation_disabled": True}
    assert runtime.calls[-1] == ("revoke_project_workspace", {
        "project": "demo", "workspace_ref": "workspace://demo",
        "expected_revision": 4, "reason": "machine retired",
    })


def main() -> int:
    asyncio.run(check())
    print("Project Workspace MCP: shared list, select and revoke use cases pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
