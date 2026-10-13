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
from oc_app.bootstrap.services import OneCreatorChannels
from oc_app.capabilities.goal import GoalRole
from oc_app.modules.goal.adapters import ObjectDbGoalRepository
from oc_app.modules.goal.domain import Area, ConflictError, Focus, Goal, GoalDomainError
from oc_app.platform.persistence.object_db import object_db_path
from oc_app.tests.content_fixture import content_fixture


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
        owner_ref="principal://founder", revision=1,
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
    with (tempfile.TemporaryDirectory(prefix="oc-app-goal-") as directory,
          content_fixture(directory, owner="founder") as content):
        from oc_app.bootstrap.storage import storage_runtime
        storage_runtime(Path(directory) / "oc.db").initialize()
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
            channels=OneCreatorChannels(goal_db_path=Path(directory) / "oc.db",
                                        storage_root=directory, principal="founder", founder=True,
                                        content_store=content.store, content_owner=content.desks.owner),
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
            "goal/context", "goal/context/list", "goal/context/read",
            "goal/context/write", "goal/context/append",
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
            "request_id": "create-writing-area",
        })
        assert created["created"] is True and created["deduped"] is False and created["status"] == "paused"
        replayed = await api.invoke("goal/upsert-area", {
            "slug": "writing", "why": "Writing makes the important reasoning inspectable.",
            "request_id": "create-writing-area",
        })
        assert replayed["created"] is False and replayed["deduped"] is True and replayed["revision"] == 1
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

        written = await api.invoke("goal/context/write", {
            "subject_ref": "goal://ship-release", "ref": "summary.md",
            "body": "Release evidence summary.\n",
        })
        assert repository.goal("ship-release").revision == 1
        read = await api.invoke_read_only("goal/context/read", {
            "subject_ref": "goal://ship-release", "ref": written["ref"],
        })
        assert read["content"] == "Release evidence summary.\n"
        assert read["etag"] == written["etag"]
        try:
            await api.invoke("goal/context/write", {
                "subject_ref": "goal://ship-release", "ref": "summary.md",
                "body": "stale", "expected_etag": "0" * 64,
            })
        except Exception as error:
            assert "etag mismatch" in str(error.__cause__)
        else:
            raise AssertionError("a stale context write was accepted")

        assert content.store.read(
            "content/goals/ship-release/context/summary.md"
        )["data"] == b"Release evidence summary.\n"
        terminal = repository.goal("ship-release").model_copy(
            update={"status": "done", "revision": 2})
        repository.save_goal(terminal, expected_revision=1)
        for operation, arguments in (
            ("write", {"ref": "summary.md", "body": "forbidden", "expected_etag": written["etag"]}),
            ("append", {"destination": "summary.md", "body": "forbidden", "expected_etag": written["etag"]}),
        ):
            try:
                await api.invoke(f"goal/context/{operation}", {
                    "subject_ref": "goal://ship-release", **arguments,
                })
            except Exception as error:
                assert isinstance(error.__cause__, PermissionError)
                assert "terminal Goal" in str(error.__cause__)
            else:
                raise AssertionError("terminal Goal context accepted a mutation")
        terminal_read = await api.invoke_read_only("goal/context/read", {
            "subject_ref": "goal://ship-release", "ref": written["ref"],
        })
        assert terminal_read == read
        assert repository.goal("ship-release").status == "done"
        assert not (Path(directory) / "durable/git/goals/ship-release").exists()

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
