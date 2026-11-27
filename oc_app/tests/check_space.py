"""The space folder: browse, change history, restore, export and import (ADR 0157)."""

from __future__ import annotations

import base64
from datetime import datetime, timedelta, timezone
import io
import json
from pathlib import Path
import tempfile
import zipfile

from oc_app.bootstrap.space import ProjectSpacePort, WorkSpacePort
from oc_app.modules.project.adapters import ObjectDbProjectRepository
from oc_app.modules.project.adapters.content_storage import ContentProjectContextStorage
from oc_app.modules.project.application import ProjectApplication
from oc_app.modules.project.context_storage import ProjectContextStorage
from oc_app.modules.project.domain import Project
from oc_app.modules.space.adapters import ContentSpaceFolder
from oc_app.modules.space.application import SpaceApplication
from oc_app.modules.space.domain import parse_project_card, parse_space_path, render_project_card
from oc_app.platform.file_history import FileHistory
from storage.providers.local import LocalContentConfig, LocalContentStore

NOW = "2026-11-10T09:00:00Z"


class Clock:
    def __init__(self) -> None:
        self.tick = 0

    def __call__(self) -> str:
        self.tick += 1
        moment = datetime(2026, 11, 10, 9, tzinfo=timezone.utc) + timedelta(seconds=self.tick)
        return moment.isoformat(timespec="milliseconds").replace("+00:00", "Z")


class FakeTeam:
    def __init__(self) -> None:
        self.committed: list[dict] = []

    def files(self) -> dict[str, bytes]:
        return {".contexture/directory.json": b"{}\n",
                "team/roles/writer/skills/tone/SKILL.md": b"---\nid: \"tone\"\n---\nBe brief.\n"}

    def history(self, *, limit: int) -> list[dict]:
        return [{"id": "team:2", "source": "team", "at": "2026-11-10T08:00:00.000Z",
                 "actor": "founder", "op": "commit", "path": "team", "size": None,
                 "before": None, "after": "sha256:" + "0" * 64, "revision": 2}][:limit]

    def preview(self, files) -> dict:
        return {"changes": len(files), "refused": [], "version": {"revision": "2"}}

    def commit(self, files, *, expected_version=None) -> dict:
        if expected_version != {"revision": "2"}:
            raise ValueError("stale Team preview")
        self.committed.append(dict(files))
        return {"revision": 3}


class FakeWorkApi:
    def list_tasks(self, *, include_archived: bool, limit: int) -> dict:
        return {"tasks": [{"id": "7", "title": "Ship", "project": None, "status": "todo",
                           "assignee": None, "dependencies": [], "description": "Ship the folder."}]}


class Space:
    """One isolated OC space: SQL Projects, local content, history and the Space owner."""

    _instances: list["Space"] = []

    def __init__(self, root: Path, *, founder: bool = True) -> None:
        from oc_app.bootstrap.storage import storage_runtime
        runtime = storage_runtime(root / "oc.db")
        runtime.initialize()
        self.runtime = runtime
        self._instances.append(self)
        self.store = LocalContentStore(LocalContentConfig(root=root / "content-root").validate())
        self.store.initialize()
        self.store.mkdir("content/projects")
        self.clock = Clock()
        self.history = FileHistory(self.store, clock=self.clock)
        self.repository = ObjectDbProjectRepository(factory=runtime.relational)
        content = ContentProjectContextStorage(self.store, history=self.history)
        context = ProjectContextStorage(
            context_factory=lambda principal, slug, collection: content.project_context(
                principal, slug, collection),
            require_content_ready=self.store.require_ready,
            authorize=lambda slug, write: "founder",
        )
        self.projects = ProjectApplication(
            self.repository, clock=lambda: NOW, context_storage=context,
            context_authorize=lambda slug, write: None, actor_ref=lambda: "principal://founder",
        )
        self.founder = founder
        self.team = FakeTeam()

        def admin() -> None:
            if not self.founder:
                raise PermissionError("space_admin_required")

        self.space = SpaceApplication(
            folder=ContentSpaceFolder(self.store, self.history, local=True),
            history=self.history, projects=ProjectSpacePort(self.projects),
            authorize_admin=admin, actor=lambda: "principal://founder", clock=self.clock,
            team=self.team, work=WorkSpacePort(FakeWorkApi()), oc_version="test",
        )

    def close(self) -> None:
        self.runtime.relational.close_pooled()
        if self in self._instances:
            self._instances.remove(self)

    def project(self, slug: str, **fields) -> None:
        self.repository.put(Project(
            slug=slug, title=fields.pop("title", slug.title()), description=f"{slug} description",
            owner_ref="principal://founder", revision=1, created_at=NOW, updated_at=NOW, **fields,
        ), expected_revision=None)


def refused(call, error: type[Exception]) -> None:
    try:
        call()
    except error:
        return
    raise AssertionError(f"expected {error.__name__}")


def check_paths_and_card() -> None:
    where = parse_space_path("/projects/demo/notes/a.md/")
    assert (where.area, where.slug, where.rest, where.editable) == ("projects", "demo", "notes/a.md", True)
    assert parse_space_path("projects/demo/documents/adr/x.md").editable
    assert parse_space_path("projects/demo/interviews/recording.bin").editable
    for bad in ("../x", "projects/demo/.oc-meta/x", "elsewhere", "projects/Bad Slug"):
        refused(lambda bad=bad: parse_space_path(bad), ValueError)
    card = parse_project_card("demo", b"---\ntitle: Demo\ntypes: goal, area\nparent: \"root\"\n---\nWhy.\n")
    assert (card.title, card.types, card.parent, card.description) == ("Demo", ("area", "goal"), "root", "Why.")
    assert parse_project_card("demo", render_project_card(card)) == card
    refused(lambda: parse_project_card("demo", b"---\nslug: other\n---\nx\n"), ValueError)


def check_browse_history_restore(root: Path) -> None:
    s = Space(root)
    s.project("demo", tags=["knowledge"])
    s.projects.write_resource("project://demo", ref="notes/a.md", body="first")
    top = s.space.tree("")
    assert [e["name"] for e in top["entries"]] == ["projects", "team", "work", "agents"]
    assert top["local_path"] == str(s.store.config.root / "content")
    assert [e["name"] for e in s.space.tree("projects")["entries"]] == ["demo"]
    names = {e["name"]: e for e in s.space.tree("projects/demo")["entries"]}
    assert set(names) == {"project.md", "notes"} and names["notes"]["editable"]
    assert not names["project.md"]["editable"]
    card = s.space.file("projects/demo/project.md")
    assert card["text"].startswith("---\nslug: \"demo\"") and "demo description" in card["text"]
    view = s.space.file("projects/demo/notes/a.md")
    assert view["text"] == "first" and view["editable"] and view["media_type"] == "text/markdown"
    assert [e["name"] for e in s.space.tree("team")["entries"]] == [".contexture", "team"]
    team_file = s.space.file("team/team/roles/writer/skills/tone/SKILL.md")
    assert team_file["text"].endswith("Be brief.\n") and not team_file["editable"]

    current = s.space.file("projects/demo/notes/a.md")["etag"]
    s.projects.write_resource("project://demo", ref="notes/a.md", body="second",
                              expected_etag=current)
    entries = s.space.history_entries("projects/demo/notes/a.md")["entries"]
    assert [e["op"] for e in entries] == ["write", "write"], entries
    assert entries[0]["actor"] == "founder" and entries[0]["before"] == entries[1]["after"]
    assert s.space.version(entries[1]["id"])["text"] == "first"

    # A change made outside OC (a file manager, an editor) is noticed and kept.
    path = s.store.config.root / "content/projects/demo/notes/a.md"
    path.write_text("edited outside", encoding="utf-8")
    entries = s.space.history_entries("projects/demo/notes/a.md")["entries"]
    assert entries[0]["op"] == "external" and entries[0]["actor"] == "external"
    assert s.space.version(entries[0]["id"])["text"] == "edited outside"

    restored = s.space.restore(entries[2]["id"])
    assert restored["changed"] and s.space.file("projects/demo/notes/a.md")["text"] == "first"
    assert s.space.restore(entries[2]["id"])["changed"] is False
    whole = s.space.history_entries("")["entries"]
    assert any(e["source"] == "team" for e in whole) and whole == sorted(
        whole, key=lambda e: e["at"], reverse=True)
    page, cursor = s.history.entries(limit=1)
    assert len(page) == 1 and cursor == page[0]["id"]
    assert s.history.entries(limit=1, cursor=cursor)[0][0]["id"] != cursor

    # Trash keeps the bytes so the deleted version can still be read back.
    etag = s.space.file("projects/demo/notes/a.md")["etag"]
    s.projects.trash_resource("project://demo", path="notes/a.md", expected_etag=etag)
    trashed = next(entry for entry in s.space.history_entries("projects/demo/notes")["entries"]
                   if entry["op"] == "trash" and entry["path"] == "projects/demo/notes/a.md")
    assert trashed["op"] == "trash" and s.space.version(trashed["id"])["text"] == "first"
    restored = s.space.restore(trashed["id"])
    assert restored["changed"] and s.space.file("projects/demo/notes/a.md")["text"] == "first"

    # Only the Founder exports, imports, reads work records and the whole history.
    s.founder = False
    for call in (lambda: s.space.export(), lambda: s.space.tree("work"), lambda: s.space.tree("agents"),
                 lambda: s.space.history_entries(""), lambda: s.space.import_preview("")):
        refused(call, PermissionError)
    assert s.space.history_entries("projects/demo")["entries"]


def check_export_import(root: Path) -> None:
    source = Space(root / "source")
    source.project("root", types=[])
    source.project("child", parent="root")
    source.projects.write_resource("project://child", ref="notes/plan.md", body="ship it")
    source.projects.upload_resource("project://child", ref="resources/logo.bin",
                                    content=base64.b64encode(b"\x00\x01").decode())
    source.store.mkdir("content/work/7/context")
    source.store.write("content/work/7/context/notes.md", b"task notes")
    source.store.mkdir("content/agents/connection-abc")
    source.store.write("content/agents/connection-abc/self.md", b"# self\n")
    archive = source.space.export(include_history=True).read()
    members = zipfile.ZipFile(io.BytesIO(archive))
    assert members.read("SPACE-FORMAT") == b"oc.space/v2\n"
    names = {path.removeprefix("space-v2/") for path in members.namelist()}
    assert {".oc/manifest.json", "projects/root/project.md", "projects/child/project.md",
            "projects/child/notes/plan.md", "projects/child/resources/logo.bin",
            "team/team/roles/writer/skills/tone/SKILL.md", "work/7/context/notes.md",
            "work/7/task.md", "agents/connection-abc/self.md"} <= names
    card = members.read("space-v2/work/7/task.md").decode()
    assert card.startswith('---\nid: "7"\ntitle: "Ship"\nproject: null') and card.endswith("Ship the folder.\n")
    assert any(name.startswith(".oc/history/log/") for name in names)
    manifest = json.loads(members.read("space-v2/.oc/manifest.json"))
    assert manifest["format"] == "oc.space/v2" and manifest["projects"] == ["child", "root"]

    target = Space(root / "target")
    target.project("child", title="Existing child")
    buffer = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(archive)) as zin, zipfile.ZipFile(buffer, "w") as zout:
        for name in zin.namelist():
            zout.writestr("my-space/" + name, zin.read(name))  # a person zipped the folder itself
        zout.writestr("my-space/space-v2/projects/orphan/notes/x.md", b"no card")
        zout.writestr("my-space/space-v2/projects/child/.oc-meta/trash/x", b"hidden")
    encoded = base64.b64encode(buffer.getvalue()).decode()
    preview = target.space.import_preview(encoded)
    assert preview["projects"]["create"] == ["root"]
    assert preview["projects"]["update"] == 2 and preview["projects"]["unchanged"] == 0
    reasons = {item["path"]: item["reason"] for item in preview["projects"]["refused"]}
    assert "projects/orphan/" in reasons and "projects/child/.oc-meta/trash/x" in reasons
    assert preview["team"]["changes"] == 2 and preview["work"]["skipped"] == 2
    assert preview["agents"]["skipped"] == 1  # an Agent rewrites its own self-description
    result = target.space.import_commit(preview["import_id"])
    assert result["projects"] == {"created": 1, "files_written": 2}, result
    assert result["team"]["revision"] == 3 and not result["failed"]
    assert target.repository.project("root").title == "Root"
    assert target.repository.project("child").title == "Existing child"  # metadata not overwritten
    assert target.space.file("projects/child/notes/plan.md")["text"] == "ship it"
    imported = target.space.history_entries("projects/child")["entries"]
    assert any(e["op"] == "write" for e in imported)
    refused(lambda: target.space.import_commit(preview["import_id"]), FileNotFoundError)
    again = target.space.import_preview(encoded)
    assert again["projects"]["create"] == [] and again["projects"]["unchanged"] == 2
    refused(lambda: target.space.import_preview(base64.b64encode(b"not a zip").decode()), ValueError)
    evil = io.BytesIO()
    with zipfile.ZipFile(evil, "w") as zout:
        zout.writestr("../escape.md", b"x")
    refused(lambda: target.space.import_preview(base64.b64encode(evil.getvalue()).decode()), ValueError)


def check_http(root: Path) -> None:
    import asyncio
    from concurrent.futures import ThreadPoolExecutor

    from contexture.core.principal import Principal

    from oc_app.http_api.space import SpaceHttpApplication
    s = Space(root)
    s.project("demo")
    s.projects.write_resource("project://demo", ref="notes/a.md", body="hello")
    person = Principal(subject="founder")

    async def authenticate(request):
        return person if request.headers.get("authorization") == "Bearer ok" else None

    http = SpaceHttpApplication(authenticate, s.space)
    released: list[bool] = []

    async def release() -> None:
        released.append(True)
    http.after_team_commit = release

    async def call(method: str, target: str, body: dict | None = None, token: str = "ok"):
        sent: list[dict] = []
        payload = json.dumps(body or {}).encode()

        async def receive():
            return {"type": "http.request", "body": payload, "more_body": False}

        async def send(message):
            sent.append(message)
        path, _, query = target.partition("?")
        scope = {"type": "http", "method": method, "path": path, "query_string": query.encode(),
                 "headers": [(b"authorization", f"Bearer {token}".encode())]}
        assert await http.try_handle(scope, receive, send)
        start = next(m for m in sent if m["type"] == "http.response.start")
        raw = b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body")
        headers = dict(start["headers"])
        if headers.get(b"content-type") == b"application/zip":
            return start["status"], raw
        return start["status"], json.loads(raw)

    async def scenario() -> None:
        assert (await call("GET", "/v1/space/tree", token="bad"))[0] == 401
        status, tree = await call("GET", "/v1/space/tree?path=projects/demo")
        assert status == 200 and {e["name"] for e in tree["entries"]} == {"project.md", "notes"}
        status, view = await call("GET", "/v1/space/file?path=projects/demo/notes/a.md")
        assert status == 200 and view["text"] == "hello"
        assert (await call("GET", "/v1/space/file?path=projects/missing/x.md"))[0] == 404
        assert (await call("GET", "/v1/space/file?path=../etc"))[0] == 422
        assert (await call("GET", "/v1/space/file"))[0] == 400
        status, history = await call("GET", "/v1/space/history?path=projects/demo&limit=5")
        assert status == 200 and history["entries"][0]["op"] == "write"
        status, archive = await call("GET", "/v1/space/export?history=1")
        assert status == 200 and zipfile.ZipFile(io.BytesIO(archive)).read(
            "space-v2/projects/demo/notes/a.md") == b"hello"
        status, preview = await call("POST", "/v1/space/import/preview",
                                     {"archive_base64": base64.b64encode(archive).decode()})
        assert status == 200 and preview["projects"]["unchanged"] == 1, preview
        status, result = await call("POST", "/v1/space/import/commit",
                                    {"import_id": preview["import_id"]})
        assert status == 200 and result["team"]["revision"] == 3 and released == [True]
        s.founder = False
        assert (await call("GET", "/v1/space/export"))[0] == 403
        assert (await call("GET", "/v1/space/nowhere"))[0] == 404

    async def run() -> None:
        asyncio.get_running_loop().set_default_executor(ThreadPoolExecutor(max_workers=1))
        try:
            await scenario()
        finally:
            await asyncio.to_thread(s.runtime.relational.close_pooled)

    s.runtime.relational.close_pooled()
    asyncio.run(run())


def main() -> int:
    check_paths_and_card()
    with tempfile.TemporaryDirectory(prefix="oc-space-") as directory:
        try:
            check_browse_history_restore(Path(directory) / "browse")
            check_export_import(Path(directory) / "transfer")
            check_http(Path(directory) / "http")
        finally:
            for fixture in list(Space._instances):
                fixture.close()
    print("Space: folder browse, change history, external edits, restore, export, import and HTTP pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
