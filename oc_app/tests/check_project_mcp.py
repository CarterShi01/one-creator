"""Project MCP tools delegate to the same application services as Cockpit."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

from contexture.core.model.system_api import SystemAPI
from contexture.server.application import compile_parts

from oc_app.capabilities.project import ProjectRole


class ProjectAPI:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict]] = []

    def upsert_project(self, **command):
        self.calls.append(("upsert_project", command))
        return {"created": True, "slug": command["slug"], "revision": 1}

    def revise_project(self, **command):
        self.calls.append(("revise_project", command))
        return {"created": False, "slug": command["slug"], "revision": 2}


async def check() -> None:
    project = ProjectAPI()
    channels = SimpleNamespace(project_api=project)
    api = SystemAPI(compile_parts(
        name="project-mcp", roots=(ProjectRole,), channels=channels,
    ).disclosure)

    created = await api.invoke("project/create-project", {
        "slug": "demo", "title": "Demo", "parent": "product", "tags": ["goal:ship"],
    })
    assert created["created"] is True
    assert project.calls[-1] == ("upsert_project", {
        "slug": "demo", "description": None, "title": "Demo",
        "parent": "product", "types": None, "tags": ["goal:ship"],
    })

    revised = await api.invoke("project/update-project", {
        "slug": "demo", "title": "Revised", "expected_revision": 1,
    })
    assert revised["revision"] == 2
    assert project.calls[-1] == ("revise_project", {
        "slug": "demo", "expected_revision": 1, "description": None,
        "title": "Revised", "parent": None, "types": None, "tags": None,
    })


def main() -> int:
    asyncio.run(check())
    print("Project MCP: create and update use cases pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
