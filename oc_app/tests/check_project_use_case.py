"""Project tree validation without a controller."""

from __future__ import annotations

import tempfile
from pathlib import Path

from oc_app.modules.project.adapters import ObjectDbProjectRepository
from oc_app.modules.project.application import ProjectApplication, ProjectDomainError


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="oc-app-project-usecase-") as directory:
        from oc_app.bootstrap.storage import storage_runtime
        storage_runtime(Path(directory) / "oc.db").initialize()
        repo = ObjectDbProjectRepository(Path(directory) / "oc.db")
        project_api = ProjectApplication(repo, clock=lambda: "2026-08-25T00:00:00Z")
        project_api.upsert_project(slug="product", title="Product",
                                   description="Long-lived product work.", tags=["area"])
        created = project_api.upsert_project(
            slug="one-creator", title="One Creator",
            description="A product that helps a person create and operate projects.",
            parent="product", tags=["category:product", "goal:ship"],
        )
        assert created["created"] and created["revision"] == 1
        try:
            project_api.upsert_project(slug="one-creator", description="A stale write should fail.")
        except ProjectDomainError:
            pass
        else:
            raise AssertionError("existing Project accepted a write without CAS")
        try:
            project_api.upsert_project(slug="bad", title="Bad",
                                       description="This names a missing parent.", parent="missing")
        except ProjectDomainError:
            pass
        else:
            raise AssertionError("missing Project parent was accepted")
        try:
            project_api.revise_project(slug="product", expected_revision=1, parent="one-creator")
        except ProjectDomainError:
            pass
        else:
            raise AssertionError("Project parent cycle was accepted")
    print("oc_app Project use case: CAS, parent existence, and cycle checks pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
