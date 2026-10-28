"""Project Type resolution is extensible, complete and fail-closed."""

from __future__ import annotations

import tempfile
from pathlib import Path

from oc_app.modules.project.adapters import ObjectDbProjectRepository
from oc_app.modules.project.application import ProjectApplication
from oc_app.modules.team.api.types import ProfileDescriptor
from oc_app.modules.team.application import TeamActor, TeamApplication


class Catalog:
    def profiles(self) -> tuple[ProfileDescriptor, ...]:
        return (
            ProfileDescriptor(
                name="area", hand="hermes", project="*", division="project",
                model="brain-model", description="Long-lived responsibility.",
                skills=("manage-area-project",),
            ),
            ProfileDescriptor(
                name="goal", hand="hermes", project="*", division="project",
                model="brain-model", description="Finite outcome.",
                skills=("manage-goal-project",),
            ),
            # This fixture is the extension proof: Project knows nothing about
            # this name and still accepts it when Team publishes the Role.
            ProfileDescriptor(
                name="research-program", hand="codex", project="*",
                division="research", model="reasoning",
                description="A governed research program.",
                skills=("manage-research-program",),
            ),
        )

    def hands(self):
        return ()

    def profile_body(self, name: str):
        return None

    def skill_body(self, name: str):
        return None


class Drafts:
    def rows(self):
        return []

    def save(self, rows):
        return None


class UnavailableCatalog(Catalog):
    def profiles(self):
        raise RuntimeError("Team catalog unavailable")


class Knowledge:
    def __init__(self) -> None:
        self.mutations = 0

    def propose(self, **command):
        self.mutations += 1
        return command

    def get(self, promotion_id: str, *, include_draft: bool = False):
        return {"promotion": {"promotion_id": promotion_id, "project": "research"}}

    def decide(self, promotion_id: str, **command):
        self.mutations += 1
        return command

    def record_receipt(self, promotion_id: str, **command):
        self.mutations += 1
        return command


def main() -> int:
    team = TeamApplication(
        Catalog(), Drafts(),
        actor=lambda: TeamActor("founder", founder=True),
        clock=lambda: "2026-10-29T00:00:00Z",
    )
    resolved = team.resolve_project_types(["research-program", "goal"])
    assert resolved["types"] == ["goal", "research-program"]
    assert [row["role_ref"] for row in resolved["required_roles"]] == [
        "team/goal", "team/research-program",
    ]
    assert resolved["complete"] and not resolved["unresolved_types"]
    missing = team.resolve_project_types(["goal", "missing"])
    assert not missing["complete"] and missing["unresolved_types"] == ["missing"]
    try:
        team.resolve_project_types(["goal", "goal"])
    except ValueError as error:
        assert "duplicates" in str(error)
    else:
        raise AssertionError("duplicate Project Types were accepted by Team resolution")
    unavailable = TeamApplication(
        UnavailableCatalog(), Drafts(),
        actor=lambda: TeamActor("founder", founder=True),
        clock=lambda: "2026-10-29T00:00:00Z",
    )
    try:
        unavailable.resolve_project_types(["goal"])
    except RuntimeError as error:
        assert "catalog unavailable" in str(error)
    else:
        raise AssertionError("Team catalog outage was misreported as an unresolved Type")

    with tempfile.TemporaryDirectory(prefix="oc-project-type-role-") as directory:
        from oc_app.bootstrap.storage import storage_runtime

        database = Path(directory) / "oc.db"
        storage_runtime(database).initialize()
        repository = ObjectDbProjectRepository(database)
        projects = ProjectApplication(
            repository,
            clock=lambda: "2026-10-29T00:00:00Z",
            type_role_resolver=team.resolve_project_types,
        )
        created = projects.upsert_project(
            slug="research", title="Research", types=["research-program"],
            description="Use a user-defined Team Role without Project code changes.",
        )
        assert created["type_roles"][0]["role_ref"] == "team/research-program"
        try:
            projects.upsert_project(
                slug="blocked", title="Blocked", types=["not-published"],
                description="A missing Type Role must prevent persistence.",
            )
        except ValueError as error:
            assert "not-published" in str(error)
        else:
            raise AssertionError("unresolved Project Type was not fail-closed")
        try:
            repository.project("blocked")
        except KeyError:
            pass
        else:
            raise AssertionError("failed typed Project leaked into storage")

        knowledge = Knowledge()
        blocked = ProjectApplication(
            repository, knowledge=knowledge,
            type_role_resolver=lambda types: {
                "types": list(types), "required_roles": [],
                "unresolved_types": list(types), "complete": False,
            },
        )
        for mutation in (
            lambda: blocked.propose_knowledge(project="research"),
            lambda: blocked.decide_knowledge_promotion("kpr_test"),
            lambda: blocked.record_knowledge_promotion_receipt("kpr_test"),
        ):
            try:
                mutation()
            except ValueError as error:
                assert "research-program" in str(error)
            else:
                raise AssertionError("typed Project knowledge mutation bypassed its Role")
        assert knowledge.mutations == 0

    print("Project Type Roles: extensible resolution and fail-closed writes pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
