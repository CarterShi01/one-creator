"""Retaining a result does not move its Task or overwrite its source context."""

import hashlib
import unittest

from oc_app.modules.project.application.knowledge_promotion import (
    ProjectKnowledgeActor, ProjectKnowledgeApplication, KnowledgePromotionConflict,
)


SOURCE = "work://task/1/context/findings.md"


class Repository:
    def __init__(self):
        self.rows = {}

    def get(self, identity):
        return self.rows.get(identity)

    def by_key(self, project, task_id, key):
        return next((row for row in self.rows.values()
                     if (row.project, row.task_id, row.idempotency_key) == (project, task_id, key)), None)

    def put(self, row):
        self.rows[row.promotion_id] = row

    def list(self, project, **kwargs):
        return [row for row in self.rows.values() if row.project == project], ""

    def update(self, row, expected_revision):
        if self.rows[row.promotion_id].revision != expected_revision:
            raise RuntimeError("revision conflict")
        self.rows[row.promotion_id] = row


class Sources:
    def __init__(self):
        self.body = "Verified interview findings."
        self.allowed = True
        self.project = None
        self.status = "done"

    def get_task(self, identity):
        return {"id": identity, "ref": "work://task/1", "project": self.project,
                "status": self.status, "dag": {"role": "task"}}

    def read_context(self, task_ref, *, ref):
        if not self.allowed:
            raise PermissionError("source access revoked")
        if ref != SOURCE:
            raise FileNotFoundError(ref)
        return {"content": self.body, "etag": hashlib.sha256(self.body.encode()).hexdigest(),
                "ref": ref, "truncated": False}

    def write_context(self, *args, **kwargs):
        raise AssertionError("retention must not need write permission on the source Task")


class Target:
    def __init__(self):
        self.files = {}
        self.annotations = {}

    def read(self, project, path, *, byte_budget):
        if path not in self.files:
            raise FileNotFoundError(path)
        return {"content": self.files[path], "etag": hashlib.sha256(self.files[path].encode()).hexdigest()}

    def write(self, project, path, body, *, expected_etag):
        if path in self.files and hashlib.sha256(self.files[path].encode()).hexdigest() != expected_etag:
            raise RuntimeError("target revision conflict")
        self.files[path] = body
        return {"etag": hashlib.sha256(body.encode()).hexdigest()}

    def metadata(self, project, path):
        return {"revision": 0, "doc_type": None, "curation": self.annotations.get(path)}

    def curate(self, project, path, **values):
        self.annotations[path] = values
        return values


class SharedResultRetentionTests(unittest.TestCase):
    def setUp(self):
        self.sources = Sources()
        self.target = Target()
        self.repo = Repository()
        projects = type("Projects", (), {"project": staticmethod(lambda slug: {"status": "active"})})()
        self.app = ProjectKnowledgeApplication(
            self.repo, projects, self.target, self.sources,
            actor=lambda: ProjectKnowledgeActor("owner", founder=True),
            clock=lambda: "2026-11-27T10:00:00Z",
            target_metadata_reader=self.target.metadata,
            record_curation=self.target.curate,
        )

    def propose(self, **changes):
        return self.app.propose(
            project="research", task_id="1", path="interviews/结论.md", title="访谈结论",
            body="A standalone conclusion.", source_refs=[SOURCE], idempotency_key="retain-1",
            **changes,
        )["promotion"]

    def approve(self, row):
        return self.app.decide(row["promotion_id"], decision="approve", expected_revision=row["revision"])

    def test_explicit_no_project_result_goes_to_target_without_source_write(self):
        row = self.propose(source_policy="explicit-task")
        self.assertNotIn("draft_body", row)
        self.assertEqual(self.app.list(project="research")["promotions"][0]["draft_ref"], row["draft_ref"])
        self.assertNotIn("draft_body", self.app.list(project="research")["promotions"][0])
        applied = self.approve(row)["promotion"]
        self.assertEqual(applied["state"], "applied")
        self.assertEqual(applied["target_ref"], "project://research/context/interviews/结论.md")
        self.assertIsNone(self.sources.project)
        self.assertIn("work://task/1", self.target.files["interviews/结论.md"])

    def test_default_does_not_silently_change_source_scope(self):
        with self.assertRaisesRegex(ValueError, "belongs to a Project"):
            self.propose()
        self.sources.project = "research"
        with self.assertRaisesRegex(PermissionError, "Root"):
            self.propose()

    def test_source_change_after_review_requires_new_proposal(self):
        row = self.propose(source_policy="explicit-task")
        self.sources.body = "A different finding."
        with self.assertRaisesRegex(KnowledgePromotionConflict, "source_changed"):
            self.approve(row)
        self.assertEqual(self.target.files, {})

    def test_source_permission_rechecked_at_approval(self):
        row = self.propose(source_policy="explicit-task")
        self.sources.allowed = False
        with self.assertRaises(PermissionError):
            self.approve(row)
        self.assertEqual(self.target.files, {})

    def test_idempotency_does_not_accept_different_text(self):
        self.propose(source_policy="explicit-task")
        self.assertEqual(self.propose(source_policy="explicit-task")["state"], "pending")
        with self.assertRaises(KnowledgePromotionConflict):
            self.app.propose(project="research", task_id="1", path="interviews/结论.md",
                             title="Changed", body="Different body", source_refs=[SOURCE],
                             idempotency_key="retain-1", source_policy="explicit-task")

    def test_archived_evidence_can_be_explicitly_retained(self):
        self.sources.status = "archived"
        self.assertEqual(self.propose(source_policy="explicit-task")["policy"]["source_state"], "archived")

    def test_category_is_not_a_closed_six_value_enum(self):
        row = self.propose(source_policy="explicit-task", genre="interview")
        applied = self.approve(row)["promotion"]
        self.assertEqual(applied["target_ref"], "project://research/context/interview/interviews/结论.md")

    def test_draft_is_visible_only_on_explicit_read(self):
        row = self.propose(source_policy="explicit-task")
        selected = self.app.get(row["promotion_id"], include_draft=True)
        self.assertEqual(selected["draft"]["content"], "A standalone conclusion.")
        self.assertNotIn("draft", self.app.get(row["promotion_id"]))

    def test_committed_annotation_failure_retries_without_reapplying_body(self):
        class Messages:
            def __init__(self):
                self.resolved = []

            def pending(self, row):
                return {"ok": True}

            def resolve(self, row):
                self.resolved.append(row["promotion_id"])

        messages = Messages()
        self.app.messages = messages
        row = self.propose(source_policy="explicit-task")
        original = self.app.record_curation

        def unavailable(*args, **kwargs):
            raise RuntimeError("metadata unavailable")

        self.app.record_curation = unavailable
        with self.assertRaises(RuntimeError) as failed:
            self.approve(row)
        self.assertTrue(failed.exception.committed)
        self.assertEqual(self.repo.get(row["promotion_id"]).state, "applied")
        self.assertEqual(messages.resolved, [])
        content = dict(self.target.files)
        self.sources.allowed = False
        self.app.record_curation = original
        result = self.approve(row)
        self.assertTrue(result["deduped"])
        self.assertEqual(content, self.target.files)
        self.assertTrue(self.target.annotations)
        self.assertEqual(messages.resolved, [row["promotion_id"]])

    def test_retry_does_not_curate_later_edited_content(self):
        row = self.propose(source_policy="explicit-task")
        self.approve(row)
        annotation = dict(self.target.annotations["interviews/结论.md"])
        self.target.files["interviews/结论.md"] = "A later ordinary edit."
        self.approve(row)
        self.assertEqual(self.target.annotations["interviews/结论.md"], annotation)


if __name__ == "__main__":
    unittest.main()
