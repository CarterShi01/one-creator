"""Project Controller → Use Case → Object DB contract check."""

from __future__ import annotations

import asyncio
import tempfile
from pathlib import Path

from contexture.core.model.system_api import SystemAPI
from contexture.server.application import compile_parts

from oc_app.app import ProjectIndexResource
from oc_app.bootstrap.services import OneCreatorChannels
from oc_app.tests.content_fixture import content_fixture
from oc_app.capabilities.goal import GoalRole
from oc_app.capabilities.project import ProjectRole
from oc_app.modules.goal.adapters import ObjectDbGoalRepository
from oc_app.modules.goal.domain import Area, Goal
from distribution.client.project_binding import ProjectBindingApplier, inspect_local_state
from distribution.client.state import ClientLayout


def seed_goal_truth(path: Path) -> None:
    repository = ObjectDbGoalRepository(path)
    area = Area(slug="product", title="Product", why="Outside users need a useful product.", budget=100,
                standard="Outside users use it every week.", status="active", objects=["Note"],
                owner_ref="principal://founder", revision=1, created_at="t", updated_at="t")
    goal = Goal(slug="ship", area="product", title="Ship", why="A release lets outside users validate the product.",
                horizon="2026-Q4", success=["Users install it without live help."], status="active",
                owner_ref="principal://founder", revision=1, created_at="t", updated_at="t")
    repository._put("area", "product", area.model_dump(mode="json"), None)
    repository._put("goal", "ship", goal.model_dump(mode="json"), None)


def error_chain(error: BaseException) -> str:
    messages = []
    current: BaseException | None = error
    while current is not None and current not in messages:
        messages.append(current)
        current = current.__cause__ or current.__context__
    return " ".join(str(item) for item in messages)


async def check() -> None:
    with (tempfile.TemporaryDirectory(prefix="oc-app-project-domain-") as directory,
          content_fixture(directory) as content):
        path = Path(directory) / "oc.db"
        from oc_app.bootstrap.storage import storage_runtime
        storage_runtime(path).initialize()
        seed_goal_truth(path)
        channels = OneCreatorChannels(goal_db_path=path, storage_root=directory,
                                     content_store=content.store, content_owner="founder",
                                     principal="founder", founder=True,
                                     allowed_projects=("one-creator",))
        compiled = compile_parts(name="project-domain", roots=(GoalRole, ProjectRole),
                                 channels=channels,
                                 resources=(ProjectIndexResource,))
        api = SystemAPI(compiled.disclosure)
        root = Path(directory) / "work"
        (root / ".git" / "info").mkdir(parents=True)
        inspected = inspect_local_state(root)
        try:
            await api.invoke("project/create-project", {
                "slug": "invalid", "title": "Invalid", "category": "lab",
                "area": "product", "root_fingerprint": "not-inspected",
                "machine_ref": "machine://workstation", "target_id": "codex",
                "expected_state_digest": inspected["state_digest"],
                "request_digest": "c" * 64,
            })
        except Exception as error:
            assert "root_fingerprint" in error_chain(error)
        else:
            raise AssertionError("Project creation accepted an invalid binding identity")
        assert (await api.invoke_read_only("project/list-projects"))["count"] == 0
        created = await api.invoke("project/create-project", {
            "slug": "one-creator", "title": "One Creator", "category": "product", "area": "product",
            "goals": ["ship"], "description": "A product for creating and operating projects.",
            "root_fingerprint": inspected["root_fingerprint"], "machine_ref": "machine://workstation",
            "target_id": "codex", "expected_state_digest": inspected["state_digest"],
            "request_digest": "c" * 64,
        })
        assert not created["created"] and created["state"] == "awaiting_local_binding"
        assert (await api.invoke_read_only("project/list-projects"))["count"] == 0
        ticket = created["binding"]["ticket"]
        manifest = channels.project_api.get_binding_manifest(ticket=ticket)["manifest"]
        receipt = ProjectBindingApplier(
            ClientLayout.resolve(Path(directory) / "client"),
            machine_ref="machine://workstation", target_ids={"codex"},
        ).apply(manifest, root=root)
        channels.project_api.record_binding_receipt(ticket=ticket, receipt=receipt)
        assert (await api.invoke_read_only("project/list-projects"))["count"] == 1
        assert (await api.read_for_a_host("project/list-projects"))["count"] == 1
        assert (await api.invoke_read_only("project/get-project", {"slug": "one-creator"}))["area"] == "product"
        components = (await api.invoke_read_only("project/get-project", {"slug": "one-creator"}))["components"]
        components["intent"]["enabled"] = False
        assert (await api.invoke("project/update-project-components", {"slug": "one-creator", "components": components, "expected_revision": 1}))["revision"] == 2
        document = channels.project_api.write_context(
            "project://one-creator", ref="design/context-role.md",
            body="# Context Role\n\nCurrent design.\n",
        )
        assert document["ref"] == "project://one-creator/context/design/context-role.md"
        assert content.store.read(
            "content/desk/projects/one-creator/documents/design/context-role.md",
            byte_budget=10000,
        )["data"] == b"# Context Role\n\nCurrent design.\n"
        for collection in ("notes", "resources"):
            managed = channels.project_api.write_context(
                "project://one-creator", ref=f"{collection}/context.md", body="Remote text.\n",
            )
            assert managed["ref"] == f"project://one-creator/context/{collection}/context.md"
            assert content.store.read(
                f"content/projects/one-creator/{collection}/context.md")["data"] == b"Remote text.\n"
            assert not channels._storage_catalog.location(
                f"project.{collection}", project="one-creator", purpose="recovery").path.exists()
        genres = await api.invoke_read_only("project/knowledge/list", {
            "subject_ref": "project://one-creator"})
        assert genres["entries"][0]["name"] == "product"
        assert genres["entries"][0]["genre"]["mode"] == "authoritative-document"
        policy_view = await api.invoke_read_only("project/knowledge/document-policy", {"slug": "one-creator"})
        assert policy_view["document_policy"]["design"]["location"] == "desk"
        policy = policy_view["document_policy"]
        policy["design"]["location"] = "project-git"
        changed = await api.invoke("project/knowledge/update-document-policy", {
            "slug": "one-creator", "document_policy": policy, "expected_revision": 2,
        })
        assert changed["revision"] == 3
        target = await api.invoke_read_only("project/knowledge/resolve-document", {
            "slug": "one-creator", "genre": "design", "path": "system.md",
        })
        assert target["location"] == "project-git" and target["relative_path"] == "docs/design/system.md"
        try:
            channels.project_api.write_context(
                "project://one-creator", ref="design/mirror.md", body="no",
            )
        except Exception as error:
            assert "native workspace path" in error_chain(error)
        else:
            raise AssertionError("project-git genre accepted a central mirror write")
        policy["design"]["location"] = "desk"
        assert (await api.invoke("project/knowledge/update-document-policy", {
            "slug": "one-creator", "document_policy": policy, "expected_revision": 3,
        }))["revision"] == 4
        paused = await api.invoke("project/pause-project", {"slug": "one-creator", "expected_revision": 4})
        assert paused["status"] == "paused" and paused["revision"] == 5
        resumed = await api.invoke("project/resume-project", {"slug": "one-creator", "expected_revision": 5})
        assert resumed["status"] == "active" and resumed["revision"] == 6
        archived = await api.invoke("project/archive-project", {"slug": "one-creator", "expected_revision": 6})
        assert archived["status"] == "archived" and archived["revision"] == 7
        try:
            channels.project_api.write_context(
                "project://one-creator", ref="design/late.md", body="late",
            )
        except Exception as error:
            assert "read-only" in error_chain(error)
        else:
            raise AssertionError("archived Project context accepted a write")
        for collection in ("notes", "resources"):
            assert channels.project_api.read_context(
                "project://one-creator", ref=f"{collection}/context.md")["content"] == "Remote text.\n"
            try:
                channels.project_api.append_context(
                    "project://one-creator", destination=f"{collection}/context.md", body="late",
                )
            except PermissionError:
                pass
            else:
                raise AssertionError("archived Project managed content accepted an append")
        try:
            await api.invoke("project/resume-project", {"slug": "one-creator", "expected_revision": 7})
        except Exception as error:
            assert "cannot transition" in error_chain(error)
        else:
            raise AssertionError("archived Project was resumed")


def main() -> int:
    asyncio.run(check())
    print("oc_app Project: Contexture controller, cross-domain policy, and Object DB pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
