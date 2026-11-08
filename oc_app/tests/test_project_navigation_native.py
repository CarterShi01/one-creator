"""Real Project SQL, Resource owner calls and strict native navigation Journal."""

import json
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from threading import RLock

import contexture
from contexture.application.managed import GraphOwner
from contexture.core.graph.canonical import thaw_json
from contexture.core.graph.errors import GraphError
from contexture.server.managed_journal import FileJournal

from oc_app.bootstrap.project_navigation import (
    EXTENSION,
    ProjectNavigationProducer,
    navigation_definition,
)
from oc_app.bootstrap.storage import storage_runtime
from oc_app.modules.project.adapters.objectdb_repository import (
    ObjectDbProjectRepository,
)
from oc_app.modules.project.application import ProjectApplication
from oc_app.modules.project.domain import Project
from oc_app.tests.test_team_graph_authoring import LATER, NOW, PinnedHost


class Resources:
    def __init__(self):
        self.entries = [{"ref": "project://child/context/notes/original.md",
                         "name": "original.md", "kind": "file", "etag": "a" * 64, "bytes": 8}]
        self.body = "Owner content, never a Role instruction"

    def list(self, slug, path, *, limit):
        if slug == "child" and not path:
            return {"entries": [{"ref": "project://child/context/notes",
                                 "name": "notes", "kind": "collection"}]}
        return {"entries": self.entries if slug == "child" and path == "notes" else []}


class Sources:
    def __init__(self, host):
        self.host, self.lock = host, RLock()

    def current(self):
        return self.host.current()

    @contextmanager
    def hold(self, context):
        with self.lock, self.host.hold(context):
            yield


class ProjectNavigationNativeTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory(prefix="oc-project-nav-", dir="/tmp"))
        self.path = Path(directory)
        self.runtime = storage_runtime(self.path / "oc.db")
        self.runtime.initialize()
        self.repository = ObjectDbProjectRepository(factory=self.runtime.relational)
        for slug, parent in (("parent", None), ("child", "parent"), ("other", None)):
            self.repository.put(Project(
                slug=slug, parent=parent, title=slug.title(), description="Stable Project container",
                owner_ref="principal://founder", revision=1, created_at=NOW, updated_at=NOW,
            ), expected_revision=None)
        self.resources = Resources()
        self.visible = {"parent", "child", "other"}
        self.api = ProjectApplication(self.repository, context_storage=self.resources,
                                      visible_projects=lambda: self.visible,
                                      access_authorize=lambda _slug, _action: None,
                                      context_authorize=lambda _slug, _write: None)
        self.host = PinnedHost()
        schema = json.loads((Path(contexture.__file__).parent.parent /
                             "spec/managed/schemas/managed.schema.json").read_text())
        self.journal = self.enterContext(FileJournal.open(self.path / "journal", schema=schema))
        self.owner = GraphOwner(self.journal, identities=self.host, admission=self.host,
                                authority_fence=self.host, approvals=self.host, clock=lambda: NOW)
        self.addCleanup(self.owner.close)
        self.graph = "oc.architecture.project-navigation-fixture"
        seed = navigation_definition(self.api.navigation_snapshot(), self.graph)
        preview = self.owner.preview_bootstrap({
            "schema": "contexture.bootstrap/v1", "graph_id": self.graph,
            "expected_revision": "0", "seed": {"inline": seed.as_json()},
            "approval_ref": "seed-approval", "idempotency_key": "navigation-seed",
            "reason": "Explicit fixture source bootstrap", "correlation_id": "seed-trace",
        }, expires_at=LATER)
        self.owner.commit_bootstrap(preview)
        self.api.navigation_producer = ProjectNavigationProducer(
            owner=self.owner, graph_id=self.graph, project_api=self.api, sources=Sources(self.host))

    def approve(self, review):
        from contexture.core.graph.canonical import canonical_digest
        self.host.grants["navigation-approved"] = canonical_digest(
            review["native"]["approval_subject"], "contexture.preview/v1")
        return self.api.commit_navigation(review, approval_ref="navigation-approved")

    def review(self, key="navigation-change"):
        return self.api.review_navigation(idempotency_key=key, correlation_id="nav-trace", expires_at=LATER)

    def test_parent_move_and_resource_directory_change_use_one_native_transaction_without_content_write(self):
        before = self.owner.read(self.graph)
        self.api.revise_project(slug="child", expected_revision=1, parent="other")
        self.resources.entries[0].update(ref="project://child/context/notes/moved.md", name="moved.md")
        review = self.review()
        self.assertEqual(review["envelope"]["commands"][0]["op"], "reconcile")
        self.assertEqual(self.owner.read(self.graph).revision, before.revision)
        self.approve(review)
        after = self.owner.read(self.graph)
        self.assertEqual(after.revision, "2")
        child = next(node for node in after.definition.nodes.values() if node.name == "child")
        original = next(node for node in before.definition.nodes.values() if node.name == "child")
        self.assertEqual(child.node_id, original.node_id)
        self.assertEqual(child.instructions, "")
        self.assertEqual(len(after.definition.nodes), 4)
        extensions = thaw_json(child.extensions)
        assert isinstance(extensions, dict)
        metadata = extensions[EXTENSION]
        assert isinstance(metadata, dict)
        self.assertEqual(metadata["parent"], "other")
        resources = metadata["resources"]
        assert isinstance(resources, list)
        entry = resources[-1]
        assert isinstance(entry, dict)
        self.assertEqual(entry["name"], "moved.md")
        self.assertEqual(self.resources.body, "Owner content, never a Role instruction")
        self.assertEqual(self.api.get_project("child")["revision"], 2)
        watermark = self.journal.watermark
        self.approve(review)
        self.assertEqual(self.journal.watermark, watermark)

    def test_changed_source_or_approval_never_publishes_stale_navigation(self):
        review = self.review()
        self.api.revise_project(slug="child", expected_revision=1, title="New display name")
        with self.assertRaises(GraphError) as raised:
            self.approve(review)
        self.assertEqual(raised.exception.code, "approval_stale")
        self.assertEqual(self.owner.read(self.graph).revision, "1")
        fresh = self.review("fresh-navigation")
        with self.assertRaises(GraphError):
            self.api.commit_navigation(fresh, approval_ref="missing-approval")
        self.assertEqual(self.owner.read(self.graph).revision, "1")

    def test_real_resource_move_receipt_and_reopened_owner_preserve_content_authority(self):
        from oc_app.modules.project.context_storage import ProjectContextStorage
        from oc_app.tests.content_fixture import content_fixture

        content = self.enterContext(content_fixture(self.path))
        self.api.context_storage = ProjectContextStorage(
            policy=lambda slug: self.repository.project(slug).document_policy,
            context_factory=content.project_context_factory,
            require_content_ready=content.store.require_ready,
            authorize=lambda _slug, _write: "founder",
        )
        written = self.api.write_resource("project://child", ref="resources/original.md",
                                          body="Original owner body.")
        moved = self.api.move_resource("project://child", source="resources/original.md",
                                      target="resources/moved.md", expected_etag=written["etag"])
        self.assertEqual(moved["ref"], "project://child/context/resources/moved.md")
        review = self.review("real-resource-move")
        self.approve(review)
        self.assertEqual(self.api.read_resource("project://child", ref=moved["ref"])["content"],
                         "Original owner body.")
        self.owner.close()
        fresh = GraphOwner(self.journal, identities=self.host, admission=self.host,
                           authority_fence=self.host, approvals=self.host, clock=lambda: NOW)
        self.addCleanup(fresh.close)
        self.api.navigation_producer = ProjectNavigationProducer(
            owner=fresh, graph_id=self.graph, project_api=self.api, sources=Sources(self.host))
        watermark = self.journal.watermark
        self.approve(review)
        self.assertEqual(self.journal.watermark, watermark)
        self.assertEqual(fresh.read(self.graph).revision, "2")
        self.assertEqual(self.api.get_project("child")["revision"], 1)

    def test_hidden_parent_is_a_restricted_root_and_truncated_sources_are_refused(self):
        self.visible.remove("parent")
        snapshot = self.api.navigation_snapshot()
        child = next(row for row in snapshot["projects"] if row["slug"] == "child")
        self.assertIsNone(child["parent"])
        self.assertTrue(child["restricted_parent"])
        self.assertNotIn('"slug": "parent"', json.dumps(snapshot))
        self.resources.entries = self.resources.entries * 1000
        with self.assertRaisesRegex(ValueError, "project_navigation_limit"):
            self.api.navigation_snapshot()

    def test_caller_cannot_change_the_review_payload_or_relabel_an_existing_receipt(self):
        review = self.review()
        changed = json.loads(json.dumps(review))
        changed["envelope"]["reason"] = "Caller changed exact source"
        with self.assertRaises(GraphError):
            self.approve(changed)
        self.assertEqual(self.owner.read(self.graph).revision, "1")
        self.approve(review)
        with self.assertRaises(GraphError):
            self.approve(changed)
