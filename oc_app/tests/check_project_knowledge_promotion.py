"""Task findings become reviewed, provenance-preserving Project knowledge."""

from __future__ import annotations

import tempfile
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
          content_fixture(directory) as content):
        root = Path(directory)
        db = root / "oc.db"
        from oc_app.bootstrap.storage import storage_runtime
        storage_runtime(db).initialize()
        project_repository = ObjectDbProjectRepository(db)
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
        ordinary_task = work.create_task(
            "Investigate API options", project="demo", acceptance=["Options are compared"],
        )["task"]
        created_task = work.create_task(
            "Discover stable API", project="demo", acceptance=["API is verified"],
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
            policy=lambda slug: project_repository.project(slug).document_policy,
            context_factory=content.project_context_factory,
            require_content_ready=content.store.require_ready,
            authorize=lambda slug, write: actor[0].principal_id,
            workspace=lambda _slug: {
                "workspace_ref": "workspace://demo", "machine_ref": "machine://sg2",
                "workspace": "/srv/demo", "verification": "confirmed",
            },
        )
        messages = Messages()
        actor = [ProjectKnowledgeActor("agent", allowed_projects=("demo",))]
        knowledge = ProjectKnowledgeApplication(
            ObjectDbKnowledgePromotionRepository(db), project_repository,
            project_context, work, actor=lambda: actor[0],
            clock=lambda: "2026-09-07T02:00:00Z", messages=messages,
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
            task_context_ref(task["id"]) + "/promotions/"
        )
        assert proposed["message_delivery"]["ok"] is True
        repeated = knowledge.propose(
            project="demo", task_id=task["id"], genre="product",
            path="stable-api.md", title="Stable API", body="ignored on retry",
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

        current = projects.get_project("demo")
        policy = current["document_policy"]
        policy["design"]["location"] = "project-git"
        projects.replace_document_policy(
            slug="demo", document_policy=policy,
            expected_revision=current["revision"],
        )
        git_proposal = knowledge.propose(
            project="demo", task_id=task["id"], genre="design",
            path="architecture/stable-api.md", title="Stable API design",
            body="# Design\n\nKeep the boundary small.",
            source_refs=[findings["ref"]], idempotency_key="stable-api-design-v1",
        )["promotion"]
        git_approved = knowledge.decide(
            git_proposal["promotion_id"], decision="approve",
            expected_revision=git_proposal["revision"],
        )["promotion"]
        assert git_approved["state"] == "approved"
        manifest = git_approved["application_manifest"]
        assert manifest["relative_path"] == "docs/design/architecture/stable-api.md"
        assert manifest["machine_ref"] == "machine://sg2"
        assert manifest["workspace"] == "/srv/demo"
        opened = knowledge.get(git_approved["promotion_id"], include_draft=True)
        assert "OC provenance" in opened["application_body"]
        receipt = {
            "schema_version": "oc.project-knowledge-receipt/1",
            "promotion_id": git_approved["promotion_id"],
            "manifest_digest": manifest["manifest_digest"],
            "target_ref": git_approved["target_ref"],
            "document_digest": manifest["document_digest"],
            "commit": "abcdef1234567890",
        }
        applied = knowledge.record_receipt(
            git_approved["promotion_id"], receipt=receipt,
            expected_revision=git_approved["revision"],
        )["promotion"]
        assert applied["state"] == "applied"
        assert applied["receipt"]["commit"] == "abcdef1234567890"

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

    print("Project Knowledge: Task draft, Founder decision, Resource apply and Git receipt pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
