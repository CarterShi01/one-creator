"""Project cross-domain Area/Goal validation without a controller."""

from __future__ import annotations

import tempfile
from pathlib import Path

from oc_app.modules.project.adapters import ObjectDbProjectRepository
from oc_app.modules.project.application import ProjectApplication, ProjectDomainError


class Goals:
    def list_areas(self) -> dict:
        return {"areas": [{"slug": "product", "status": "active"}]}

    def list_goals(self) -> dict:
        return {"goals": [{"slug": "ship", "status": "active"}]}


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="oc-app-project-usecase-") as directory:
        from oc_app.bootstrap.storage import storage_runtime
        storage_runtime(Path(directory) / "oc.db").initialize()
        repo = ObjectDbProjectRepository(Path(directory) / "oc.db")
        project_api = ProjectApplication(repo, Goals(), clock=lambda: "2026-08-25T00:00:00Z")
        created = project_api.upsert_project(slug="one-creator", title="One Creator", category="product",
                                             description="A product that helps a person create and operate projects.", area="product", goals=["ship"])
        assert created["created"] and created["revision"] == 1
        try:
            project_api.upsert_project(slug="one-creator", description="A stale write should fail.")
        except ProjectDomainError:
            pass
        else:
            raise AssertionError("existing Project accepted a write without CAS")
        try:
            project_api.upsert_project(slug="bad", title="Bad", category="product", description="This names a missing area.", area="missing")
        except ProjectDomainError:
            pass
        else:
            raise AssertionError("inactive Area was accepted")
    print("oc_app Project use case: CAS and active Area/Goal checks pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
