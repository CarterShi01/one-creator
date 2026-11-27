"""Task findings become reviewed, provenance-preserving Project knowledge."""

from __future__ import annotations

import tempfile
from contextlib import ExitStack
from pathlib import Path

from oc_app.tests.content_fixture import content_fixture
from oc_app.kernel.references import task_context_ref
from oc_app.modules.project.adapters import (
    ObjectDbKnowledgePromotionRepository, ObjectDbProjectRepository,
)
from oc_app.modules.project.application import (
    ProjectApplication, ProjectKnowledgeActor, ProjectKnowledgeApplication,
)
from oc_app.modules.project.context_storage import ProjectContextStorage
from oc_app.modules.work.application import WorkActor, WorkApplication
from oc_app.tests.check_work import MemoryStore


class Messages:
    def __init__(self):
        self.pending_ids = []
        self.resolved_ids = []

    def pending(self, value):
        self.pending_ids.append(value["promotion_id"])
        return {"ok": True, "created": True}

    def resolve(self, value):
        self.resolved_ids.append(value["promotion_id"])
        return {"ok": True}


def main() -> int:
    with (tempfile.TemporaryDirectory(prefix="oc-project-knowledge-") as directory,
          content_fixture(directory) as content, ExitStack() as cleanup):
        root = Path(directory)
        db = root / "oc.db"
        from oc_app.bootstrap.storage import storage_runtime
        runtime = storage_runtime(db)
        runtime.initialize()
        cleanup.callback(runtime.relational.close_pooled)
        project_repository = ObjectDbProjectRepository(factory=runtime.relational)
        projects = ProjectApplication(
            project_repository, clock=lambda: "2026-09-07T01:00:00Z",
        )
        projects.upsert_project(
            slug="demo", title="Demo", tags=["category:product", "goal:ship"],
            description="Knowledge promotion contract test.",
        )
        task_storage = content.tasks
        work = WorkApplication(
            MemoryStore(),
            actor=lambda: WorkActor("agent", allowed_projects=("demo",)),
            project_lookup=projects.get_project, context_storage=task_storage,
        )
        created_task = work.create_task(
            "Discover stable API", project="demo", acceptance=["API is verified"],
        )["task"]
        ordinary_task = work.create_task(
            "Investigate API options", project="demo", acceptance=["Options are compared"],
            affair_root_id=created_task["id"],
        )["task"]
        work.add_dependency(created_task["id"], ordinary_task["id"])
        task = work.get_task(created_task["id"])
        assert task["dag"]["role"] == "root"
        assert work.get_task(ordinary_task["id"])["dag"]["role"] == "task"
        task_ref = f"work://task/{task['id']}"
        findings = work.write_context(
            task_ref, ref="findings.md",
            body="The stable API uses one reviewed entry point.\n",
        )
        project_context = ProjectContextStorage(
            context_factory=content.project_context_factory,
            require_content_ready=content.store.require_ready,
            authorize=lambda slug, write: actor[0].principal_id,
        )
        messages = Messages()
        actor = [ProjectKnowledgeActor("agent", allowed_projects=("demo",))]
        projects.context_storage = project_context
        knowledge = ProjectKnowledgeApplication(
            ObjectDbKnowledgePromotionRepository(factory=runtime.relational), project_repository,
            project_context, work, actor=lambda: actor[0],
            clock=lambda: "2026-09-07T02:00:00Z", messages=messages,
            target_metadata_reader=lambda slug, path: projects.read_resource_metadata(
                f"project://{slug}", ref=path,
            ),
            record_curation=project_context.record_curation,
        )
        loose = work.create_task("Unfiled finding", acceptance=["It is written"])["task"]
        try:
            knowledge.propose(
                project="demo", task_id=loose["id"], genre="research",
                path="loose.md", title="Loose", body="# Loose",
                source_refs=[task_context_ref(loose["id"], "findings.md")],
                idempotency_key="loose-v1",
            )
        except ValueError as error:
            assert "belongs to a Project" in str(error)
        else:
            raise AssertionError("a Task without a Project proposed Project knowledge")
        ordinary_ref = f"work://task/{ordinary_task['id']}"
        ordinary_findings = work.write_context(
            ordinary_ref, ref="findings.md", body="Compared available APIs.\n",
        )
        try:
            knowledge.propose(
                project="demo", task_id=ordinary_task["id"], genre="research",
                path="api-options.md", title="API options", body="# API options",
                source_refs=[ordinary_findings["ref"]], idempotency_key="ordinary-v1",
            )
        except PermissionError as error:
            assert "unique Root Task" in str(error)
        else:
            raise AssertionError("an ordinary Task proposed long-term Project knowledge")

        proposed = knowledge.propose(
            project="demo", task_id=task["id"], genre="product",
            path="stable-api.md", title="Stable API",
            body="# Stable API\n\nUse one reviewed entry point.",
            source_refs=[findings["ref"]], idempotency_key="stable-api-v1",
        )
        promotion = proposed["promotion"]
        assert promotion["state"] == "pending"
        assert promotion["draft_ref"].startswith(
            "project-knowledge://"
        )
        assert proposed["message_delivery"]["ok"] is True
        repeated = knowledge.propose(
            project="demo", task_id=task["id"], genre="product",
            path="stable-api.md", title="Stable API", body="# Stable API\n\nUse one reviewed entry point.",
            source_refs=[findings["ref"]], idempotency_key="stable-api-v1",
        )
        assert repeated["deduped"] is True
        assert repeated["promotion"]["promotion_id"] == promotion["promotion_id"]
        assert knowledge.list(project="demo", state="pending")["count"] == 1
        try:
            knowledge.decide(
                promotion["promotion_id"], decision="approve",
                expected_revision=promotion["revision"],
            )
        except PermissionError as error:
            assert "founder-only" in str(error)
        else:
            raise AssertionError("a non-founder approved curated knowledge")

        actor[0] = ProjectKnowledgeActor("founder", founder=True)
        approved = knowledge.decide(
            promotion["promotion_id"], decision="approve",
            expected_revision=promotion["revision"], note="Useful across future Tasks.",
        )["promotion"]
        assert approved["state"] == "applied"
        document = project_context.read("demo", "product/stable-api.md", byte_budget=10000)
        assert "OC provenance" in document["content"]
        assert findings["ref"] in document["content"]
        assert messages.resolved_ids == [promotion["promotion_id"]]

        # Every genre is written to the Project's own documents; there is no
        # policy or Git target any more.
        assert approved["target_ref"] == "project://demo/context/product/stable-api.md"
        assert approved["target_location"] == "project-resource"
        stored = content.store.read("content/projects/demo/product/stable-api.md")["data"]
        assert stored.decode() == document["content"]
        assert projects.read_resource_metadata(
            "project://demo", ref="product/stable-api.md",
        )["curation_state"] == "curated"
        design = knowledge.propose(
            project="demo", task_id=task["id"], genre="design",
            path="architecture/stable-api.md", title="Stable API design",
            body="# Design\n\nKeep the boundary small.",
            source_refs=[findings["ref"]], idempotency_key="stable-api-design-v1",
        )["promotion"]
        assert design["target_ref"] == "project://demo/context/design/architecture/stable-api.md"
        applied = knowledge.decide(
            design["promotion_id"], decision="approve",
            expected_revision=design["revision"],
        )["promotion"]
        assert applied["state"] == "applied"
        assert "OC provenance" in project_context.read(
            "demo", "design/architecture/stable-api.md", byte_budget=10000)["content"]

        try:
            knowledge.propose(
                project="demo", task_id=task["id"], genre="research",
                path="bad.md", title="Bad", body="bad",
                source_refs=["memory://project/demo/other.md"],
                idempotency_key="bad-source",
            )
        except ValueError as error:
            assert "selected Task Context" in str(error)
        else:
            raise AssertionError("promotion accepted unrelated long-term memory as evidence")

        archived = projects.get_project("demo")
        projects.transition_project(
            slug="demo", expected_revision=archived["revision"], to="archived",
        )
        try:
            knowledge.propose(
                project="demo", task_id=task["id"], genre="research",
                path="late.md", title="Late", body="late",
                source_refs=[findings["ref"]], idempotency_key="archived-project",
            )
        except PermissionError as error:
            assert "archived Project" in str(error)
        else:
            raise AssertionError("knowledge was proposed into an archived Project")

    print("Project Knowledge: Task draft, Founder decision and Resource apply pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
