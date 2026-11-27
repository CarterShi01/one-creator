"""Unified Project Resource operations retain Memory and Task Context ability."""

from __future__ import annotations

from pathlib import Path
import base64
import tempfile

from oc_app.modules.project.adapters import ObjectDbProjectRepository
from oc_app.modules.project.adapters.project_files import (
    ProjectFilesFactory,
    ProjectResourceConflict,
    ProjectResourceLimit,
)
from oc_app.modules.project.application import ProjectApplication
from oc_app.platform.file_history import FileHistory
from oc_app.modules.project.context_storage import ProjectContextStorage
from oc_app.modules.project.domain import Project
from oc_app.tests.content_fixture import content_fixture


NOW = "2026-10-20T14:00:00Z"


class ResourceSearch:
    """Small application-port fake; the OpenViking adapter has its own test."""

    def find(self, query: str, *, projects: list[str], limit: int = 20) -> list[dict]:
        if query != "Durable" or "demo" not in projects:
            return []
        return [{
            "ref": "project://demo/context/resources/overview.md",
            "name": "overview.md", "snippet": "Durable project resource.",
            "score": 0.8, "scope": "project-resource", "project": "demo",
        }][:limit]


def main() -> int:
    with (tempfile.TemporaryDirectory(prefix="oc-project-resource-") as directory,
          content_fixture(directory) as content):
        from oc_app.bootstrap.storage import storage_runtime
        runtime = storage_runtime(Path(directory) / "oc.db")
        runtime.initialize()
        projects = ObjectDbProjectRepository(factory=runtime.relational)
        projects.put(Project(
            slug="demo", title="Demo", tags=["knowledge"],
            description="Unified Project Resource test.",
            owner_ref="principal://founder", revision=1,
            created_at=NOW, updated_at=NOW,
        ), expected_revision=None)
        context = ProjectContextStorage(
            context_factory=content.project_context_factory,
            require_content_ready=content.store.require_ready,
            authorize=lambda slug, write: "founder",
        )
        app = ProjectApplication(
            projects, clock=lambda: NOW, context_storage=context,
            context_authorize=lambda slug, write: None,
            resource_search=ResourceSearch(),
        )

        file_factory = ProjectFilesFactory(content.store)
        files = file_factory.for_project("founder", "demo")
        files.mkdir("resources/files")
        created = files.write("resources/files/a.bin", b"\x00\xff\r\ncontent")
        assert created["ref"] == "project://demo/context/resources/files/a.bin"
        assert files.read("resources/files/a.bin", byte_budget=2)["data"] == b"\x00\xff"
        assert files.read("resources/files/a.bin", byte_budget=2)["truncated"] is True
        before = files.stat("resources/files")["etag"]
        for etag in (None, "sha256:stale"):
            try:
                files.write("resources/files/a.bin", b"conflict", expected_etag=etag)
            except ProjectResourceConflict:
                pass
            else:
                raise AssertionError("Project Resource create/CAS conflict was accepted")
        updated = files.write(
            "resources/files/a.bin", b"updated", expected_etag=created["etag"],
        )
        assert files.stat("resources/files")["etag"] != before
        # Recycling deletes and keeps the bytes in the space history only.
        history = FileHistory(content.store)
        kept = ProjectFilesFactory(content.store, history=history).for_project("founder", "demo")
        trashed = kept.trash("resources/files", expected_etag=kept.stat("resources/files")["etag"])
        assert trashed["kind"] == "directory" and len(trashed["history"]) == 1
        entry = history.entry(trashed["history"][0])
        assert entry["op"] == "trash" and entry["path"] == "projects/demo/resources/files/a.bin"
        assert history.content(entry["before"]) == b"updated"
        try:
            files.stat("resources/files")
        except FileNotFoundError:
            pass
        else:
            raise AssertionError("a recycled folder is still in the Project")

        limited = ProjectFilesFactory(
            content.store, quota_bytes=7,
        ).for_project("founder", "quota")
        first_limited = limited.write("resources/a", b"1234")
        try:
            limited.write("resources/b", b"5678")
        except ProjectResourceLimit:
            pass
        else:
            raise AssertionError("Project Resource quota was not enforced")
        limited.write("resources/a", b"1234567", expected_etag=first_limited["etag"])

        written = app.write_resource(
            "project://demo", ref="resources/overview.md",
            body="# Overview\n\nDurable project resource.\n",
        )
        assert written["ref"] == "project://demo/context/resources/overview.md"
        appended = app.append_resource(
            "project://demo", destination="resources/memory/memory.md",
            title="Decision", body="Keep one Project tree.",
        )
        assert appended["ref"] == "project://demo/context/resources/memory/memory.md"
        listing = app.list_resources("project://demo", path="")
        assert {row["name"] for row in listing["entries"]} == {"resources"}
        body = app.read_resource("project://demo", ref=written["ref"])
        assert "Durable project resource" in body["content"]
        resource_tail = app.read_resource(
            "project://demo", ref=written["ref"],
            byte_budget=18, tail_bytes=18,
        )
        assert resource_tail["content"] == "project resource.\n"
        assert resource_tail["encoding"] == "utf-8"
        assert resource_tail["view"] == {
            "mode": "tail", "start_byte": body["bytes"] - 18,
            "end_byte": body["bytes"],
        }
        runbook = app.write_resource(
            "project://demo", ref="runbook/watch.md",
            body="# Watch\n\nDurable project resource.\n",
        )
        runbook_body = app.read_resource("project://demo", ref=runbook["ref"])
        tail = app.read_resource(
            "project://demo", ref=runbook["ref"],
            byte_budget=18, tail_bytes=18,
        )
        assert tail["content"] == "project resource.\n"
        assert tail["truncated"] is True
        assert tail["view"] == {
            "mode": "tail", "start_byte": runbook_body["bytes"] - 18,
            "end_byte": runbook_body["bytes"],
        }
        try:
            app.read_resource(
                "project://demo", ref=runbook["ref"],
                byte_budget=8, tail_bytes=9,
            )
        except ValueError as failure:
            assert str(failure) == "tail_bytes must not exceed byte_budget"
        else:
            raise AssertionError("tail_bytes bypassed its output budget")

        directory = app.mkdir_resource("project://demo", path="resources/review")
        assert directory["ref"] == "project://demo/context/resources/review"
        draft = app.write_resource(
            "project://demo", ref="resources/review/draft.txt", body="Move me.",
        )
        moved = app.move_resource(
            "project://demo", source="resources/review/draft.txt",
            target="resources/review/final.txt", expected_etag=draft["etag"],
        )
        assert moved["ref"] == "project://demo/context/resources/review/final.txt"
        trashed = app.trash_resource(
            "project://demo", path="resources/review/final.txt",
            expected_etag=moved["etag"],
        )
        assert trashed["history"] == [] and trashed["kind"] == "file"
        try:
            app.read_resource("project://demo", ref=moved["ref"])
        except FileNotFoundError:
            pass
        else:
            raise AssertionError("a recycled page is still readable")
        app.mkdir_resource("project://demo", path="interviews")
        app.mkdir_resource("project://demo", path="product/plans")
        try:
            app.mkdir_resource("project://demo", path="projects/other/notes/a.md")
        except PermissionError:
            pass
        else:
            raise AssertionError("a directory write escaped the selected Project")
        # The space path names the same file as the Project path.
        spaced = app.write_resource("project://demo", ref="projects/demo/notes/space.md", body="Same file.")
        assert spaced["ref"] == "project://demo/context/notes/space.md"
        roots = {entry["name"]: entry["editable"]
                 for entry in app.list_resources("project://demo")["entries"]}
        assert roots["notes"] and roots["resources"] and roots["product"] and roots["interviews"]
        binary = b"\x00\xffProject Resource"
        uploaded = app.upload_resource(
            "project://demo", ref="resources/archive.bin",
            content=base64.b64encode(binary).decode("ascii"), encoding="base64",
        )
        binary_body = app.read_resource("project://demo", ref=uploaded["ref"])
        assert binary_body["encoding"] == "base64"
        assert base64.b64decode(binary_body["content"]) == binary

        # ADR 0156: Task Context belongs to Work, never to a Project's Resources.
        written_task = content.tasks.write("42", "findings.md", "Task evidence.",
                                           expected_etag=None)
        task_ref = written_task["ref"]
        assert task_ref == "work://task/42/context/findings.md"
        try:
            app.read_resource("project://demo", ref=task_ref)
        except PermissionError:
            pass
        else:
            raise AssertionError("a Project Resource read reached Task Context")

        hits = app.search_resources("Durable", project="demo")
        assert any(hit["ref"] == written["ref"] for hit in hits["hits"])
        assert app.search_resources("Durable", tag="missing")["count"] == 0

        try:
            app.read_resource("project://demo", ref="project://other/context/resources/a.md")
        except PermissionError:
            pass
        else:
            raise AssertionError("cross-Project Resource ref was accepted")
        try:
            app.write_resource("project://demo", ref=task_ref, body="bypass")
        except PermissionError:
            pass
        else:
            raise AssertionError("generic Resource write bypassed Task Context lifecycle")

    print("Project Resources: tree mutations, recycling into history, search, append and Task Context isolation pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
