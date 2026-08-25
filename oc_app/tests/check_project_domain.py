"""Project Controller → Use Case → Object DB contract check."""

from __future__ import annotations

import asyncio
import tempfile
from pathlib import Path

from contexture.core.model.system_api import SystemAPI
from contexture.server.application import compile_parts

from oc_app.app import ProjectIndexResource
from oc_app.bootstrap.services import OneCreatorChannels
from oc_app.capabilities.goal import GoalRole
from oc_app.capabilities.project import ProjectRole
from oc_app.modules.goal.adapters import ObjectDbGoalRepository
from oc_app.modules.goal.domain import Area, Goal, default_goal_context


def seed_goal_truth(path: Path) -> None:
    repository = ObjectDbGoalRepository(path)
    area = Area(slug="product", title="Product", why="Outside users need a useful product.", budget=100,
                standard="Outside users use it every week.", status="active", objects=["Note"],
                owner_ref="principal://founder", revision=1, created_at="t", updated_at="t")
    goal = Goal(slug="ship", area="product", title="Ship", why="A release lets outside users validate the product.",
                horizon="2026-Q4", success=["Users install it without live help."], status="active",
                context=default_goal_context(), owner_ref="principal://founder", revision=1, created_at="t", updated_at="t")
    repository._put("area", "product", area.model_dump(mode="json"), None)
    repository._put("goal", "ship", goal.model_dump(mode="json"), None)


async def check() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-app-project-domain-") as directory:
        path = Path(directory) / "oc.db"
        seed_goal_truth(path)
        compiled = compile_parts(name="project-domain", roots=(GoalRole, ProjectRole),
                                 channels=OneCreatorChannels(goal_db_path=path), resources=(ProjectIndexResource,))
        api = SystemAPI(compiled.disclosure)
        created = await api.invoke("project/upsert-project", {
            "slug": "one-creator", "title": "One Creator", "category": "product", "area": "product",
            "goals": ["ship"], "description": "A product for creating and operating projects.",
        })
        assert created["created"] and created["revision"] == 1
        assert (await api.invoke_read_only("project/list-projects"))["count"] == 1
        assert (await api.read_for_a_host("project/list-projects"))["count"] == 1
        assert (await api.invoke_read_only("project/get-project", {"slug": "one-creator"}))["area"] == "product"
        components = (await api.invoke_read_only("project/get-project", {"slug": "one-creator"}))["components"]
        components["memory"]["enabled"] = False
        assert (await api.invoke("project/update-project-components", {"slug": "one-creator", "components": components, "expected_revision": 1}))["revision"] == 2
        context = (await api.invoke_read_only("project/get-project", {"slug": "one-creator"}))["context"]
        context["environment"]["explicit_refs"] = ["repo://one-creator/docs"]
        assert (await api.invoke("project/context/update-project-context", {"slug": "one-creator", "context": context, "expected_revision": 2}))["revision"] == 3
        paused = await api.invoke("project/pause-project", {"slug": "one-creator", "expected_revision": 3})
        assert paused["status"] == "paused" and paused["revision"] == 4
        resumed = await api.invoke("project/resume-project", {"slug": "one-creator", "expected_revision": 4})
        assert resumed["status"] == "active" and resumed["revision"] == 5
        archived = await api.invoke("project/archive-project", {"slug": "one-creator", "expected_revision": 5})
        assert archived["status"] == "archived" and archived["revision"] == 6
        try:
            await api.invoke("project/resume-project", {"slug": "one-creator", "expected_revision": 6})
        except Exception as error:
            assert "cannot transition" in str(error)
        else:
            raise AssertionError("archived Project was resumed")


def main() -> int:
    asyncio.run(check())
    print("oc_app Project: Contexture controller, cross-domain policy, and Object DB pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
