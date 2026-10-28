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
        def resolve_types(types: list[str]) -> dict:
            missing = sorted(set(types) - {"area", "goal"})
            return {
                "types": sorted(types),
                "required_roles": [
                    {"type": item, "role_ref": f"team/{item}"}
                    for item in sorted(types) if item not in missing
                ],
                "unresolved_types": missing,
                "complete": not missing,
            }

        project_api = ProjectApplication(
            repo, clock=lambda: "2026-08-25T00:00:00Z",
            type_role_resolver=resolve_types,
        )
        project_api.upsert_project(slug="product", title="Product",
                                   description="Long-lived product work.", types=["area"])
        created = project_api.upsert_project(
            slug="one-creator", title="One Creator",
            description="A product that helps a person create and operate projects.",
            parent="product", types=["goal"],
            tags=["category:product", "goal:ship"],
        )
        assert created["created"] and created["revision"] == 1
        assert created["type_roles"] == [{"type": "goal", "role_ref": "team/goal"}]
        try:
            project_api.upsert_project(
                slug="unresolved", title="Unresolved", types=["unknown"],
                description="Must fail closed when the required Role is absent.",
            )
        except ValueError as error:
            assert "unknown" in str(error)
        else:
            raise AssertionError("Project with an unresolved Type Role was persisted")
        try:
            ProjectApplication(repo).transition_project(
                slug="product", expected_revision=1, to="paused",
            )
        except RuntimeError as error:
            assert "resolver" in str(error)
        else:
            raise AssertionError("typed Project write bypassed the Type Role resolver")
        try:
            ProjectApplication(repo).revise_project(
                slug="product", expected_revision=1, types=[],
            )
        except RuntimeError as error:
            assert "resolver" in str(error)
        else:
            raise AssertionError("removing a Type bypassed its current Type Role")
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
