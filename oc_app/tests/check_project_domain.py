"""Project Controller → Use Case → Object DB contract check."""

from __future__ import annotations

import asyncio
import json
import tempfile
from pathlib import Path

from contexture import Principal
from contexture.core.model.system_api import SystemAPI
from contexture.server.application import compile_parts

from oc_app.app import ProjectIndexResource
from oc_app.bootstrap.services import OneCreatorChannels
from oc_app.http_api.application import build_module_route_api
from oc_app.tests.content_fixture import content_fixture
from oc_app.capabilities.project import ProjectRole
from oc_app.modules.project.adapters import ObjectDbProjectRepository
from oc_app.modules.project.domain import Project


def seed_parent_project(path: Path) -> None:
    ObjectDbProjectRepository(path).put(Project(
        slug="product", title="Product", types=["area"],
        description="Outside users need a useful product.",
        owner_ref="principal://founder", revision=1, created_at="t", updated_at="t",
    ), expected_revision=None)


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
        seed_parent_project(path)
        channels = OneCreatorChannels(goal_db_path=path, storage_root=directory,
                                     content_store=content.store,
                                     principal="founder", founder=True,
                                     allowed_projects=("one-creator",))
        compiled = compile_parts(name="project-domain", roots=(ProjectRole,),
                                 channels=channels,
                                 resources=(ProjectIndexResource,))
        api = SystemAPI(compiled.disclosure)
        assert (await api.invoke_read_only("project/list-projects"))["count"] == 1
        created = await api.invoke("project/create-project", {
            "slug": "one-creator", "title": "One Creator", "parent": "product",
            "types": ["goal"],
            "tags": ["category:product", "goal:ship"],
            "description": "A product for creating and operating projects.",
        })
        assert created["created"] and created["revision"] == 1
        assert created["type_roles"][0]["role_ref"] == "team/goal"
        assert (await api.invoke_read_only("project/list-projects"))["count"] == 2
        assert (await api.read_for_a_host("project/list-projects"))["count"] == 2
        project = await api.invoke_read_only("project/get-project", {"slug": "one-creator"})
        assert project["parent"] == "product" and project["types"] == ["goal"]
        assert project["tags"] == ["category:product", "goal:ship"]
        document = channels.project_api.write_resource(
            "project://one-creator", ref="design/context-role.md",
            body="# Context Role\n\nCurrent design.\n",
        )
        assert document["ref"] == "project://one-creator/context/design/context-role.md"
        assert content.store.read(
            "content/projects/one-creator/design/context-role.md",
            byte_budget=10000,
        )["data"] == b"# Context Role\n\nCurrent design.\n"
        for collection in ("notes", "resources"):
            managed = channels.project_api.write_resource(
                "project://one-creator", ref=f"{collection}/context.md", body="Remote text.\n",
            )
            assert managed["ref"] == f"project://one-creator/context/{collection}/context.md"
            assert content.store.read(
                f"content/projects/one-creator/{collection}/context.md")["data"] == b"Remote text.\n"
            assert not channels._storage_catalog.location(
                f"project.{collection}", project="one-creator", purpose="recovery").path.exists()
        genres = await api.invoke_read_only("project/resource/list", {
            "project": "one-creator"})
        assert [row["name"] for row in genres["entries"]] == ["design", "notes", "resources"]
        assert genres["entries"][0]["metadata"]["doc_type"] == "design"
        paused = await api.invoke("project/pause-project", {"slug": "one-creator", "expected_revision": 1})
        assert paused["status"] == "paused" and paused["revision"] == 2
        resumed = await api.invoke("project/resume-project", {"slug": "one-creator", "expected_revision": 2})
        assert resumed["status"] == "active" and resumed["revision"] == 3
        archived = await api.invoke("project/archive-project", {"slug": "one-creator", "expected_revision": 3})
        assert archived["status"] == "archived" and archived["revision"] == 4
        try:
            channels.project_api.write_resource(
                "project://one-creator", ref="design/late.md", body="late",
            )
        except Exception as error:
            assert "read-only" in error_chain(error)
        else:
            raise AssertionError("archived Project context accepted a write")
        for collection in ("notes", "resources"):
            assert channels.project_api.read_resource(
                "project://one-creator", ref=f"{collection}/context.md")["content"] == "Remote text.\n"
            try:
                channels.project_api.append_resource(
                    "project://one-creator", destination=f"{collection}/context.md", body="late",
                )
            except PermissionError:
                pass
            else:
                raise AssertionError("archived Project managed content accepted an append")
        try:
            await api.invoke("project/resume-project", {"slug": "one-creator", "expected_revision": 6})
        except Exception as error:
            assert "cannot transition" in error_chain(error)
        else:
            raise AssertionError("archived Project was resumed")

        # The page reaches the same lifecycle through three human routes.
        web = build_module_route_api(channels, PageAuth())
        await api.invoke("project/create-project", {
            "slug": "side", "title": "Side", "parent": "product", "types": ["goal"],
            "description": "A side project."})
        assert await post(web, "/v1/projects/pause", {"slug": "side", "expected_revision": 1}) == (
            200, "paused", 2)
        stale = await post(web, "/v1/projects/resume", {"slug": "side", "expected_revision": 1})
        assert stale[0] == 409, stale
        assert await post(web, "/v1/projects/resume", {"slug": "side", "expected_revision": 2}) == (
            200, "active", 3)
        assert await post(web, "/v1/projects/archive", {"slug": "side", "expected_revision": 3}) == (
            200, "archived", 4)
        assert (await post(web, "/v1/projects/resume", {"slug": "side", "expected_revision": 4}))[0] == 422


class PageAuth:
    async def __call__(self, request):
        return Principal(subject="founder", claims={"credential_kind": "account_session"})


async def post(app, path: str, body: dict) -> tuple:
    sent: list[dict] = []

    async def receive():
        return {"type": "http.request", "body": json.dumps(body).encode(), "more_body": False}

    async def send(message):
        sent.append(message)

    await app.try_handle({"type": "http", "method": "POST", "path": path, "query_string": b"",
                          "headers": [(b"authorization", b"Bearer page")]}, receive, send)
    value = json.loads(b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body"))
    return sent[0]["status"], value.get("status"), value.get("revision")


def main() -> int:
    asyncio.run(check())
    print("oc_app Project: Contexture controller, cross-domain policy, and Object DB pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
