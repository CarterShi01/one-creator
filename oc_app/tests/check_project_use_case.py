"""Project cross-domain Area/Goal validation without a controller."""

from __future__ import annotations

import tempfile
from pathlib import Path

from oc_app.domains.goal.models.entities import Area, Goal, default_goal_context
from oc_app.domains.project.infrastructure import ObjectDbProjectRepository
from oc_app.domains.project.models.repository import ProjectDomainError
from oc_app.domains.project.use_cases import upsert_project


class Goals:
    def __init__(self) -> None:
        self.area = Area(slug="product", title="Product", why="Outside users need a useful product.", budget=100,
                         standard="An outside user uses it weekly.", status="active", objects=["Note"],
                         owner_ref="principal://founder", revision=1, created_at="t", updated_at="t")
        self.goal = Goal(slug="ship", area="product", title="Ship", why="A release validates the product with users.",
                         horizon="2026-Q4", success=["Users install it without live help."], status="active",
                         context=default_goal_context(), owner_ref="principal://founder", revision=1, created_at="t", updated_at="t")

    def sorted_areas(self): return [self.area]
    def sorted_goals(self): return [self.goal]


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="oc-app-project-usecase-") as directory:
        repo = ObjectDbProjectRepository(Path(directory) / "oc.db")
        goal_truth = Goals()
        created = upsert_project(repo, goal_truth, slug="one-creator", title="One Creator", category="product",
                                 description="A product that helps a person create and operate projects.", area="product", goals=["ship"])
        assert created["created"] and created["revision"] == 1
        try:
            upsert_project(repo, goal_truth, slug="one-creator", description="A stale write should fail.")
        except ProjectDomainError:
            pass
        else:
            raise AssertionError("existing Project accepted a write without CAS")
        try:
            upsert_project(repo, goal_truth, slug="bad", title="Bad", category="product", description="This names a missing area.", area="missing")
        except ProjectDomainError:
            pass
        else:
            raise AssertionError("inactive Area was accepted")
    print("oc_app Project use case: CAS and active Area/Goal checks pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
