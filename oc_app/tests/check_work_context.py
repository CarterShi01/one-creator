"""Task execution and Publication share one storage-backed Context tree."""

from __future__ import annotations

import asyncio
import tempfile
from types import SimpleNamespace

from contexture.core.model.system_api import SystemAPI
from contexture.server.application import compile_parts

from oc_app.capabilities.work import WorkRole
from oc_app.modules.work.application import WorkActor, WorkApplication
from oc_app.tests.content_fixture import content_fixture
from oc_app.kernel.references import task_context_ref
from oc_app.tests.check_work import MemoryStore


async def check() -> None:
    with (tempfile.TemporaryDirectory(prefix="oc-task-context-") as directory,
          content_fixture(directory) as content):
        store = MemoryStore()
        task_context = content.tasks
        application = WorkApplication(
            store,
            actor=lambda: WorkActor("alice", allowed_projects=("demo",)),
            project_lookup=lambda slug: {"slug": slug},
            context_storage=task_context,
        )
        created = application.create_task("Prepare release", project="demo", acceptance=["Release is verified"], spec={
            "objective": "Ship a verified release",
            "desired_outcomes": ["Users receive the build"],
            "success_criteria": ["Release is verified"],
            "source_refs": ["project://demo"],
        })
        task_id = created["task"]["id"]
        task_ref = f"work://task/{task_id}"
        original_revision = application.get_task(task_id)["revision"]
        view = application.context_view(task_id, project="demo")
        assert view["schema_version"] == "oc.task-context-view/2"
        assert view["scope"] == "task" and view["trust"] == "working"
        assert view["documents"][0]["name"] == "spec.md"
        assert "Ship a verified release" in view["documents"][0]["content"]

        stored_spec = task_context.read(task_id, "spec.md", byte_budget=4096)
        assert "Ship a verified release" in stored_spec["content"]

        compiled = compile_parts(
            name="work-context-test",
            roots=(WorkRole,),
            channels=SimpleNamespace(
                work_api=application,
            ),
        )
        api = SystemAPI(compiled.disclosure)

        work = await api.open("work")
        assert {role["ref"] for role in work["roles"]} == {
            "work/planning", "work/task-execution", "work/root-task-execution",
            "work/task-context", "work/claim",
        }
        assert "Task context body" not in str(work)
        execution = await api.open("work/task-execution")
        assert execution["post_process"] == "work/task-execution/task-result"
        assert "contexture-mcp framework instruction" in execution["instructions"]
        assert "PostProcess:" in execution["instructions"]
        # 02-16: both execution Roles use the five Tools of one shared Role.
        assert not execution["tools"] and "work/task-context" in execution["instructions"]
        publication = await api.open("work/task-execution/task-result")
        assert not publication["tools"] and "work/task-context" in publication["instructions"]
        context = await api.open("work/task-context")
        assert {tool["ref"] for tool in context["tools"]} == {
            "work/task-context/list-context", "work/task-context/read-context",
            "work/task-context/append-notes", "work/task-context/write-result",
            "work/task-context/append-result",
        }
        root_execution = await api.open("work/root-task-execution")
        assert root_execution["post_process"] == (
            "work/root-task-execution/root-task-result"
        )
        root_publication = await api.open("work/root-task-execution/root-task-result")
        assert root_publication["post_process"] == (
            "work/root-task-execution/root-task-result/project-knowledge"
        )

        written = await api.invoke("work/task-context/append-notes", {
            "subject_ref": task_ref,
            "body": "Task context body.\n",
        })
        assert written["ref"] == f"{task_context_ref(task_id)}/notes.md"
        listing = await api.invoke_read_only("work/task-context/list-context", {
            "subject_ref": task_ref,
        })
        notes_entry = next(row for row in listing["entries"] if row["name"] == "notes.md")
        assert "content" not in notes_entry
        selected = await api.invoke_read_only("work/task-context/read-context", {
            "subject_ref": task_ref,
            "ref": written["ref"],
        })
        assert "Task context body." in selected["content"]
        assert application.get_task(task_id)["revision"] == original_revision

        appended = await api.invoke("work/task-context/append-result", {
            "subject_ref": task_ref,
            "document": "findings.md",
            "title": "Verified output",
            "body": "Continue from the verified build.",
        })
        assert appended["ref"] == f"{task_context_ref(task_id)}/findings.md"
        incomplete = application.completion_decision(task_id)
        assert incomplete["allowed"] is False
        assert incomplete["missing"] == ["验收通过结论"]
        await api.invoke("work/task-context/append-result", {
            "subject_ref": task_ref,
            "document": "acceptance.md",
            "body": "Release is verified.\n\nOC-ACCEPTANCE: PASS",
        })
        passed = application.completion_decision(task_id)
        assert passed["allowed"] is True
        assert passed["policy_id"] == "oc.work.task-collaboration"
        assert passed["outcome"] == "succeeded"
        application.write_context(
            task_ref, ref="acceptance.md",
            body="One bounded criterion remains.\n\nOC-ACCEPTANCE: PARTIAL",
        )
        partial = application.completion_decision(task_id, outcome="partial")
        assert partial["allowed"] is True
        assert application.completion_decision(task_id)["allowed"] is False
        application.write_context(
            task_ref, ref="acceptance.md",
            body="A real blocker remains.\n\nOC-ACCEPTANCE: BLOCKED",
        )
        blocked = application.completion_decision(task_id, outcome="blocked")
        assert blocked["allowed"] is True
        application.write_context(
            task_ref, ref="acceptance.md",
            body="Contradictory conclusions are invalid.\n\n"
                 "OC-ACCEPTANCE: PASS\nOC-ACCEPTANCE: PARTIAL",
        )
        contradictory = application.completion_decision(task_id, outcome="succeeded")
        assert contradictory["allowed"] is False
        assert contradictory["acceptance_conclusion_count"] == 2
        application.write_context(
            task_ref, ref="acceptance.md",
            body="Release is verified.\n\nOC-ACCEPTANCE: PASS",
        )
        assert application.move_task(task_id, "done")["task"]["status"] == "done"

        for managed in ("spec.md", "brief.md", "inherited.md"):
            try:
                application.write_context(task_ref, ref=managed, body="replace")
            except Exception as error:
                assert "managed by the Task workflow" in str(error)
            else:
                raise AssertionError(f"Task Context allowed an Agent to replace {managed}")

        # A Task without a Project inherits from a Project Task it depends on.
        other_id = application.create_task("Other task")["task"]["id"]
        other_ref = f"work://task/{other_id}"
        application.add_dependency(other_id, task_id)
        prepared = application.prepare_context(other_id)
        assert prepared["dependencies"] == 1 and len(prepared["sources"]) == 1
        inherited = await api.invoke_read_only("work/task-context/read-context", {
            "subject_ref": other_ref, "ref": "inherited.md",
        })
        assert f"{task_context_ref(task_id)}/findings.md" in inherited["content"]
        assert "Continue from the verified build." in inherited["content"]
        try:
            await api.invoke_read_only("work/task-context/read-context", {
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

        application.remove_dependency(other_id, task_id)
        application.archive_task(task_id)
        historical = application.list_tasks(project="demo", include_archived=True)
        archived_row = next(task for task in historical["tasks"] if task["id"] == task_id)
        assert archived_row["status"] == "archived"
        assert application.context_view(task_id)["trust"] == "archived"
        assert "Task context body." in (await api.invoke_read_only(
            "work/task-context/read-context", {
                "subject_ref": task_ref, "ref": "notes.md",
            },
        ))["content"]
        try:
            application.write_context(task_ref, ref="late.md", body="late")
        except Exception as error:
            assert "read-only" in str(error)
        else:
            raise AssertionError("archived Task Context accepted a write")

        expected = f"content/work/{task_id}/context/notes.md"
        assert b"Task context body." in content.store.read(expected, byte_budget=10000)["data"]
        inherited_path = f"content/work/{other_id}/context/inherited.md"
        assert b"Continue from the verified build." in content.store.read(
            inherited_path, byte_budget=10000,
        )["data"]
        assert prepared["context_ref"] == f"work://task/{other_id}/context"
        try:
            application.list_context(f"kanban://demo/_work/{task_id}")
        except ValueError as error:
            assert "work://task/" in str(error)
        else:
            raise AssertionError("a retired Task ref still addressed Task Context")


def main() -> int:
    asyncio.run(check())
    print("Work Context: execution, Publication, DAG inheritance, isolation, and archive policy pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
