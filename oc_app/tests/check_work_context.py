"""Task execution and Publication share one storage-backed Context tree."""

from __future__ import annotations

import asyncio
import tempfile
from pathlib import Path
from types import SimpleNamespace

from contexture.core.model.system_api import SystemAPI
from contexture.server.application import compile_parts
from storage.api import StorageCatalog

from oc_app.capabilities.work import WorkRole
from oc_app.modules.work.application import WorkActor, WorkApplication
from oc_app.modules.memory.adapters import TaskContextStorage
from oc_app.modules.memory.api import MemoryActor
from oc_app.modules.memory.application import MemoryApplication
from oc_app.modules.memory.domain import task_context_ref
from oc_app.tests.check_work import MemoryStore


async def check() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-task-context-") as directory:
        store = MemoryStore()
        task_context = TaskContextStorage(StorageCatalog(storage_root=Path(directory)))
        application = WorkApplication(
            store,
            actor=lambda: WorkActor("alice", allowed_projects=("demo",)),
            project_lookup=lambda slug: {"slug": slug},
            context_storage=task_context,
        )
        created = application.create_task("demo", "Prepare release", acceptance=["Release is verified"], spec={
            "objective": "Ship a verified release",
            "desired_outcomes": ["Users receive the build"],
            "success_criteria": ["Release is verified"],
            "source_refs": ["project://demo"],
        })
        task_id = created["task"]["id"]
        task_ref = f"kanban://demo/_work/{task_id}"
        original_revision = application.get_task("demo", task_id)["revision"]
        view = application.context_view("demo", task_id)
        assert view["schema_version"] == "oc.task-context-view/2"
        assert view["scope"] == "task" and view["trust"] == "working"
        assert view["documents"][0]["name"] == "spec.md"
        assert "Ship a verified release" in view["documents"][0]["content"]

        memory = MemoryApplication(
            documents=SimpleNamespace(), task_context=task_context,
            actor=lambda: MemoryActor("alice", allowed_projects=("demo",)),
        )
        memory_body = memory.read(f"{task_context_ref('demo', task_id)}/spec.md")
        assert memory_body["scope"] == "task"
        assert "Ship a verified release" in memory_body["body"]

        compiled = compile_parts(
            name="work-context-test",
            roots=(WorkRole,),
            channels=SimpleNamespace(
                work_api=application,
                automation_api=SimpleNamespace(attempts=lambda *_args, **_kwargs: {}),
            ),
        )
        api = SystemAPI(compiled.disclosure)

        work = await api.open("work")
        assert {role["ref"] for role in work["roles"]} == {
            "work/planning", "work/task-execution", "work/root-task-execution",
        }
        assert "Task context body" not in str(work)
        execution = await api.open("work/task-execution")
        assert execution["post_process"] == "work/task-execution/task-result"
        assert "contexture-mcp framework instruction" in execution["instructions"]
        assert "PostProcess:" in execution["instructions"]
        assert {tool["ref"] for tool in execution["tools"]} == {
            "work/task-execution/list-context",
            "work/task-execution/read-context",
            "work/task-execution/append-notes",
        }
        publication = await api.open("work/task-execution/task-result")
        assert {tool["ref"] for tool in publication["tools"]} == {
            "work/task-execution/task-result/read-context",
            "work/task-execution/task-result/write-result",
            "work/task-execution/task-result/append-result",
        }
        root_execution = await api.open("work/root-task-execution")
        assert root_execution["post_process"] == (
            "work/root-task-execution/root-task-result"
        )
        root_publication = await api.open("work/root-task-execution/root-task-result")
        assert root_publication["post_process"] == (
            "work/root-task-execution/root-task-result/project-knowledge"
        )

        written = await api.invoke("work/task-execution/append-notes", {
            "subject_ref": task_ref,
            "body": "Task context body.\n",
        })
        assert written["ref"] == f"{task_context_ref('demo', task_id)}/notes.md"
        listing = await api.invoke_read_only("work/task-execution/list-context", {
            "subject_ref": task_ref,
        })
        notes_entry = next(row for row in listing["entries"] if row["name"] == "notes.md")
        assert "content" not in notes_entry
        selected = await api.invoke_read_only("work/task-execution/read-context", {
            "subject_ref": task_ref,
            "ref": written["ref"],
        })
        assert "Task context body." in selected["content"]
        assert application.get_task("demo", task_id)["revision"] == original_revision

        appended = await api.invoke("work/task-execution/task-result/append-result", {
            "subject_ref": task_ref,
            "document": "findings.md",
            "title": "Verified output",
            "body": "Continue from the verified build.",
        })
        assert appended["ref"] == f"{task_context_ref('demo', task_id)}/findings.md"
        incomplete = application.completion_decision("demo", task_id)
        assert incomplete["allowed"] is False
        assert incomplete["missing"] == ["验收通过结论"]
        await api.invoke("work/task-execution/task-result/append-result", {
            "subject_ref": task_ref,
            "document": "acceptance.md",
            "body": "Release is verified.\n\nOC-ACCEPTANCE: PASS",
        })
        passed = application.completion_decision("demo", task_id)
        assert passed["allowed"] is True
        assert passed["policy_id"] == "oc.work.task-collaboration"
        assert application.move_task("demo", task_id, "done")["task"]["status"] == "done"

        for managed in ("spec.md", "brief.md", "inherited.md"):
            try:
                application.write_context(task_ref, ref=managed, body="replace")
            except Exception as error:
                assert "managed by the Task workflow" in str(error)
            else:
                raise AssertionError(f"Task Context allowed an Agent to replace {managed}")

        other_id = application.create_task("demo", "Other task")["task"]["id"]
        other_ref = f"kanban://demo/_work/{other_id}"
        application.add_dependency("demo", other_id, task_id)
        prepared = application.prepare_context("demo", other_id)
        assert prepared["dependencies"] == 1 and len(prepared["sources"]) == 1
        inherited = await api.invoke_read_only("work/task-execution/read-context", {
            "subject_ref": other_ref, "ref": "inherited.md",
        })
        assert f"{task_context_ref('demo', task_id)}/findings.md" in inherited["content"]
        assert "Continue from the verified build." in inherited["content"]
        try:
            await api.invoke_read_only("work/task-execution/read-context", {
                "subject_ref": other_ref,
                "ref": written["ref"],
            })
        except Exception as error:
            assert "another Task" in str(error)
        else:
            raise AssertionError("one Task read another Task's Context")

        try:
            application.write_context(task_ref, ref="../escape.md", body="escape")
        except Exception as error:
            messages = " ".join(
                str(candidate)
                for candidate in (error, error.__cause__, error.__context__)
                if candidate is not None
            )
            assert "invalid context path" in messages
        else:
            raise AssertionError("Task Context accepted path traversal")

        application.remove_dependency("demo", other_id, task_id)
        application.archive_task("demo", task_id)
        historical = application.task_records("demo")
        archived_row = next(task for task in historical["tasks"] if task["id"] == task_id)
        assert archived_row["status"] == "archived"
        assert application.context_view("demo", task_id)["trust"] == "archived"
        assert "Task context body." in (await api.invoke_read_only(
            "work/task-execution/read-context", {
                "subject_ref": task_ref, "ref": "notes.md",
            },
        ))["content"]
        try:
            application.write_context(task_ref, ref="late.md", body="late")
        except Exception as error:
            assert "read-only" in str(error)
        else:
            raise AssertionError("archived Task Context accepted a write")

        expected = (Path(directory) / "durable/git/projects/demo/tasks"
                    / task_id / "context/notes.md")
        assert "Task context body." in expected.read_text(encoding="utf-8")


def main() -> int:
    asyncio.run(check())
    print("Work Context: execution, Publication, DAG inheritance, isolation, and archive policy pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
