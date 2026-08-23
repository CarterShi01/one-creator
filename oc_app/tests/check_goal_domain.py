"""End-to-end contract check for the first ``oc_app`` vertical slice.

Run with ``uv run python -m oc_app.tests.check_goal_domain``.  It uses a
temporary Object DB and exercises the public Contexture binding; it never
opens the configured production database.
"""

from __future__ import annotations

import asyncio
import json
import os
import tempfile
from pathlib import Path

from contexture.core.model.system_api import Refused, SystemAPI
from contexture.server.application import compile_parts

from oc_app.app import AreasResource, CurrentFocusResource, GoalObjectShapesResource, GoalsResource
from oc_app.channels import OneCreatorChannels
from oc_app.domains.goal import GoalRole
from oc_app.domains.goal.infrastructure import ObjectDbGoalRepository
from oc_app.domains.goal.models.entities import Area, Focus, Goal, default_goal_context
from oc_app.domains.goal.models.repository import ConflictError, GoalDomainError
from oc_app.persistence.object_db import object_db_path


def _seed(repository: ObjectDbGoalRepository) -> None:
    """Create the human-owned state that public tools intentionally cannot set."""

    area = Area(
        slug="product", title="Product",
        why="People should be able to use the product without our help.",
        budget=100, standard="Someone outside the team used it this week.", status="active",
        objects=["Note"], owner_ref="principal://founder", revision=1,
        created_at="2026-08-22T00:00:00Z", updated_at="2026-08-22T00:00:00Z",
    )
    goal = Goal(
        slug="ship-release", area="product", title="Ship release",
        why="A real release lets outside users validate the product.", horizon="2026-Q4",
        success=["Outside users install the release without live help."], status="active",
        context=default_goal_context(), owner_ref="principal://founder", revision=1,
        created_at="2026-08-22T00:00:00Z", updated_at="2026-08-22T00:00:00Z",
    )
    focus = Focus(
        main_thread="Ship the first release.", week_top=["Publish the install path"],
        not_doing=["A rewrite"], owner_ref="principal://founder", revision=1,
        created_at="2026-08-22T00:00:00Z", updated_at="2026-08-22T00:00:00Z",
    )
    assert repository._put("area", area.slug, area.model_dump(mode="json"), None)
    assert repository._put("goal", goal.slug, goal.model_dump(mode="json"), None)
    assert repository._put("focus", "current", focus.model_dump(mode="json"), None)


async def check() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-app-goal-") as directory:
        repository = ObjectDbGoalRepository(Path(directory) / "oc.db")
        if not os.environ.get("OC_STORAGE_ROOT"):
            try:
                object_db_path()
            except Exception as error:
                # A normal application write must not silently choose a local
                # directory when production Storage is absent.
                assert "OC_STORAGE_ROOT" in str(error)
            else:
                raise AssertionError("production Object DB path unexpectedly fell back to a local directory")
        _seed(repository)
        compiled = compile_parts(
            name="one-creator-test", roots=(GoalRole,),
            channels=OneCreatorChannels(goal_db_path=Path(directory) / "oc.db"),
            resources=(AreasResource, GoalsResource, CurrentFocusResource, GoalObjectShapesResource),
        )
        compiled.server()
        assert {resource.uri for resource in compiled.resources} == {
            "area://index", "goal://index", "goal://focus", "goal://objects",
        }
        assert {ref for ref, _ in compiled.index.walk()} == {
            "goal", "goal/review-attention", "goal/list-areas", "goal/list-goals",
            "goal/get-area", "goal/get-goal", "goal/upsert-area", "goal/upsert-goal",
            "goal/update-focus", "goal/current-focus", "goal/object-shapes",
            # Context management is its own child Role: a read tool that compiles
            # the bounded pack and the write tool that edits the config.
            "goal/context", "goal/context/goal-context", "goal/context/update-goal-context",
        }

        api = SystemAPI(compiled.disclosure)
        assert [role["ref"] for role in (await api.discover())["roles"]] == ["goal"]
        assert (await api.invoke_read_only("goal/list-areas"))["active_budget_sum"] == 100
        assert (await api.invoke_read_only("goal/get-goal", {"slug": "ship-release"}))["area"] == "product"
        assert (await api.read_for_a_host("goal/list-areas"))["count"] == 1
        assert (await api.read_for_a_host("goal/list-goals"))["count"] == 1
        assert json.loads(await api.read_for_a_host("goal/current-focus"))["revision"] == 1
        assert "Area" in json.loads(await api.read_for_a_host("goal/object-shapes"))

        created = await api.invoke("goal/upsert-area", {
            "slug": "writing", "why": "Writing makes the important reasoning inspectable.",
        })
        assert created["created"] is True and created["status"] == "paused"
        revised = await api.invoke("goal/upsert-area", {
            "slug": "writing", "why": "Writing keeps important reasoning inspectable.",
            "expected_revision": 1,
        })
        assert revised["revision"] == 2
        try:
            await api.invoke("goal/upsert-area", {
                "slug": "writing", "why": "A stale writer must never replace new state.",
                "expected_revision": 1,
            })
        except Exception as error:
            assert isinstance(error.__cause__, ConflictError)
        else:
            raise AssertionError("a stale compare-and-set write was accepted")

        try:
            await api.invoke("goal/upsert-goal", {
                "slug": "wrong-owner", "why": "A goal cannot belong to a paused attention area.",
                "area": "writing",
            })
        except Exception as error:
            assert isinstance(error.__cause__, GoalDomainError)
        else:
            raise AssertionError("a goal was assigned to an inactive area")

        goal = repository.goal("ship-release")
        invalid_context = goal.context.model_dump(mode="json")
        invalid_context["environment"]["inheritance"] = ["project", "goals", "workitem"]
        # All three scopes are part of the frozen legacy Goal configuration;
        # accepting them is a compatibility requirement, not a new feature.
        valid_context = await api.invoke("goal/context/update-goal-context", {
            "slug": goal.slug, "context": invalid_context, "expected_revision": goal.revision,
        })
        assert valid_context["revision"] == 2
        invalid_context = repository.goal("ship-release").context.model_dump(mode="json")
        invalid_context["environment"]["explicit_refs"] = ["not-a-uri"]
        try:
            await api.invoke("goal/context/update-goal-context", {
                "slug": goal.slug, "context": invalid_context, "expected_revision": 2,
            })
        except Exception as error:
            assert "stable URI" in str(error)
        else:
            raise AssertionError("an invalid context reference was accepted")

        try:
            await api.invoke_read_only("goal/upsert-area", {
                "slug": "wrong-door", "why": "A write must use the writing gateway every time.",
            })
        except Refused:
            pass
        else:
            raise AssertionError("the read-only gateway accepted a write")


def main() -> int:
    asyncio.run(check())
    print("oc_app Goal: application, resources, reads, writes, and CAS pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
