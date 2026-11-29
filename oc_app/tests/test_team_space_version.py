"""Whole-directory CAS against the real native GraphOwner and a test memory journal."""

from contextlib import nullcontext
import hashlib
import json
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from uuid import uuid4

from contexture.application.managed import GraphOwner
from contexture.core.graph.canonical import canonical_json
from contexture.core.graph.directory import encode_directory, parse_front_matter, render_front_matter
from contexture.core.graph.errors import GraphError
from contexture.core.graph.policy import AdmissionDecision, VerifiedApproval, VerifiedContext

from oc_app.bootstrap.graph_policy import later, utc_now
from oc_app.bootstrap.space import ManagedTeamSpace
from oc_app.kernel.failures import RevisionConflict
from oc_app.platform.change_operations import OperationEvidenceError
from oc_app.tests.test_graph_bootstrap import Host
from oc_app.tests.test_team_methods import method_fixture


def detached(value):
    return json.loads(canonical_json(value))


class MemoryJournal:
    """Test-only JournalPort; exercises native owner semantics, not disk durability."""

    durability = "test-memory"

    def __init__(self):
        self.store_id = str(uuid4())
        self._records = []
        self._receipts = {}

    @property
    def watermark(self):
        return str(len(self._records))

    def records(self, *, after="0"):
        return detached(self._records[int(after):])

    def get_receipt(self, actor_ref, idempotency_key):
        value = self._receipts.get((actor_ref, idempotency_key))
        return detached(value) if value is not None else None

    def append(self, events, *, actor_ref, command_receipt=None, correlation_id=None,
               event_batch_id=None, written_at=None):
        receipt = detached(command_receipt) if command_receipt is not None else None
        if receipt is not None:
            key = (actor_ref, receipt["idempotency_key"])
            prior = self._receipts.get(key)
            if prior is not None:
                if prior["request_digest"] != receipt["request_digest"]:
                    raise GraphError("idempotency_conflict", "Test journal key already exists")
                return detached(self._records[int(prior["journal_seq"]) - 1])
        record = {
            "schema": "contexture.journal-record/v1", "store_id": self.store_id,
            "journal_seq": str(len(self._records) + 1), "event_batch_id": event_batch_id or str(uuid4()),
            "prev_record_hash": self._records[-1]["record_hash"] if self._records else None,
            "events": detached(events), "actor_ref": actor_ref,
            "correlation_id": correlation_id, "written_at": written_at,
        }
        if receipt is not None:
            record["command_receipt"] = receipt
        record["record_hash"] = "sha256:" + hashlib.sha256(canonical_json(record)).hexdigest()
        self._records.append(record)
        if receipt is not None:
            self._receipts[key] = receipt
        return detached(record)


class SpaceHost(Host):
    denied_operation = None

    def current(self):
        return VerifiedContext("actor", "tenant", "1",
                               frozenset({"graph.bootstrap", "graph.roots", "graph.approve"}))

    def principal_context(self):
        return self.current()

    def deployment(self, reason):
        return nullcontext()

    def approve(self, subject_digest, *, context):
        return "test-approved"

    def decide(self, request):
        return AdmissionDecision(
            request.operation != self.denied_operation, self.current().authority_revision,
            frozenset((*request.impact, *request.reference_targets)),
        )

    def verify(self, context, reference, subject_digest, now):
        return VerifiedApproval(context.actor_id, context.tenant_id, context.authority_revision,
                                subject_digest, later(now, 600))


class TeamSpaceVersionTests(unittest.TestCase):
    def setUp(self):
        _, _, projection, catalog, _, _, _ = method_fixture()
        self.host = SpaceHost()
        self.journal = MemoryJournal()
        self.owner = GraphOwner(
            self.journal, identities=self.host, admission=self.host, authority_fence=self.host,
            approvals=self.host, clock=utc_now, use_snapshots=False,
        )
        self.addCleanup(self.owner.close)
        self.graph_id = projection.plan.definition.graph_id
        seed = {
            "schema": "contexture.bootstrap/v1", "graph_id": self.graph_id,
            "expected_revision": "0", "seed": {"inline": projection.plan.definition.as_json()},
            "approval_ref": "test-approved", "idempotency_key": "team-space-seed",
            "reason": "Isolated native memory fixture", "correlation_id": "team-space-seed",
        }
        self.owner.commit_bootstrap(self.owner.preview_bootstrap(seed, expires_at=later(utc_now(), 300)))
        self.directory = ManagedTeamSpace(SimpleNamespace(
            owner=self.owner, graph_id=self.graph_id, policy=self.host,
            bridge=SimpleNamespace(team_catalog=catalog),
        ))

    def files(self, *, changed=True):
        head = self.owner.read(self.graph_id)
        files = encode_directory(head.definition, node_ids=["method-id"], revision=head.revision)
        if changed:
            path = next(path for path in files if path.endswith("/SKILL.md"))
            fields, body = parse_front_matter(files[path], path)
            fields["description"] = "Reviewed imported method"
            files[path] = render_front_matter(fields, body)
        return files

    def concurrent_change(self):
        head = self.owner.read(self.graph_id)
        key = "concurrent-" + self.journal.watermark
        preview = self.owner.preview({
            "schema": "contexture.transaction/v1", "graph_id": self.graph_id,
            "base_revision": head.revision, "idempotency_key": key, "reason": "Concurrent native edit",
            "correlation_id": key, "commands": [{
                "op": "update_node", "node_id": "business-id",
                "set_fields": {"description": "Concurrent responsibility edit"}, "unset_fields": [],
            }],
        }, expires_at=later(utc_now(), 300))
        return self.owner.commit(preview, approval_ref="test-approved")

    def assert_original_method(self):
        self.assertEqual(self.owner.read(self.graph_id).definition.nodes["method-id"].description,
                         "Check independent evidence")

    def assert_revision_conflict(self, error):
        self.assertIsInstance(error, RevisionConflict)
        self.assertEqual(error.error_code, "revision_conflict")
        self.assertIsInstance(error.__cause__, GraphError)
        self.assertEqual(error.__cause__.code, "revision_conflict")

    def test_exact_preview_version_commits_against_unchanged_native_head(self):
        files = self.files()
        head = self.owner.read(self.graph_id)
        preview = self.directory.preview(files)
        self.assertEqual(preview["refused"], [])
        self.assertEqual(preview["version"], {
            "schema": "oc.team-directory-version/1", "graph_id": self.graph_id,
            "revision": head.revision, "definition_digest": head.definition_digest,
        })
        self.assertEqual(self.journal.watermark, "1")
        committed = self.directory.commit(files, expected_version=preview["version"])
        self.assertEqual(committed["revision"], 2)
        self.assertEqual(self.journal.watermark, "2")
        self.assertEqual(self.owner.read(self.graph_id).definition.nodes["method-id"].description,
                         "Reviewed imported method")

    def test_stale_preview_conflicts_before_reinterpreting_directory(self):
        files = self.files()
        preview = self.directory.preview(files)
        self.concurrent_change()
        with patch.object(self.directory, "_proposal", side_effect=AssertionError("stale files reinterpreted")):
            with self.assertRaises(RevisionConflict) as failure:
                self.directory.commit(files, expected_version=preview["version"])
        self.assert_revision_conflict(failure.exception)
        self.assertEqual(self.journal.watermark, "2")
        self.assert_original_method()

    def test_native_merge_rebase_race_does_not_replace_reviewed_base(self):
        files = self.files()
        preview = self.directory.preview(files)
        native_merge = self.owner.merge_envelope

        def racing_merge(*args, **kwargs):
            self.concurrent_change()
            return native_merge(*args, **kwargs)

        with patch.object(self.owner, "merge_envelope", side_effect=racing_merge):
            with self.assertRaises(RevisionConflict) as failure:
                self.directory.commit(files, expected_version=preview["version"])
        self.assert_revision_conflict(failure.exception)
        self.assertEqual(self.journal.watermark, "2")
        self.assert_original_method()

    def test_native_commit_cas_still_refuses_a_later_head_change(self):
        files = self.files()
        preview = self.directory.preview(files)
        native_commit = self.owner.commit
        armed = True

        def racing_commit(receipt, **kwargs):
            nonlocal armed
            if armed:
                armed = False
                self.concurrent_change()
            return native_commit(receipt, **kwargs)

        with patch.object(self.owner, "commit", side_effect=racing_commit):
            with self.assertRaises(RevisionConflict) as failure:
                self.directory.commit(files, expected_version=preview["version"])
        self.assert_revision_conflict(failure.exception)
        self.assertEqual(self.journal.watermark, "2")
        self.assert_original_method()

    def test_head_change_before_native_preview_remains_an_explicit_conflict(self):
        files = self.files()
        preview = self.directory.preview(files)
        native_preview = self.owner.preview
        armed = True

        def racing_preview(envelope, **kwargs):
            nonlocal armed
            if armed:
                armed = False
                self.concurrent_change()
            return native_preview(envelope, **kwargs)

        with patch.object(self.owner, "preview", side_effect=racing_preview):
            with self.assertRaises(RevisionConflict) as failure:
                self.directory.commit(files, expected_version=preview["version"])
        self.assert_revision_conflict(failure.exception)
        self.assertEqual(self.journal.watermark, "2")
        self.assert_original_method()

    def test_definition_digest_is_part_of_the_fence_and_invalid_shape_is_refused(self):
        files = self.files()
        version = self.directory.preview(files)["version"]
        with self.assertRaises(RevisionConflict) as failure:
            self.directory.commit(files, expected_version={**version, "definition_digest": "sha256:" + "0" * 64})
        self.assert_revision_conflict(failure.exception)
        with self.assertRaisesRegex(ValueError, "team_directory_version_invalid"):
            self.directory.commit(files, expected_version={"revision": version["revision"]})
        self.assertEqual(self.journal.watermark, "1")

    def test_legacy_commit_without_token_and_noop_preview_remain_compatible(self):
        unchanged = self.files(changed=False)
        preview = self.directory.preview(unchanged)
        self.assertEqual(preview["changes"], 0)
        self.assertEqual(preview["version"]["revision"], "1")
        self.assertEqual(self.directory.commit(unchanged, expected_version=preview["version"]), {"revision": None})
        self.assertEqual(self.journal.watermark, "1")
        self.assertEqual(self.directory.commit(self.files())["revision"], 2)

    def test_native_permission_denials_translate_without_writes_and_keep_cause(self):
        files = self.files()
        version = self.directory.preview(files)["version"]
        for operation in ("graph.read", "graph.preview", "graph.transition"):
            with self.subTest(operation=operation):
                self.host.denied_operation = operation
                try:
                    with self.assertRaises(PermissionError) as failure:
                        self.directory.commit(files, expected_version=version)
                finally:
                    self.host.denied_operation = None
                self.assertIsInstance(failure.exception.__cause__, GraphError)
                self.assertEqual(failure.exception.__cause__.code, "permission_denied")
                self.assertEqual(self.journal.watermark, "1")
                self.assert_original_method()

    def test_unknown_native_errors_propagate_unchanged(self):
        files = self.files()
        version = self.directory.preview(files)["version"]
        for stage in ("preview", "commit"):
            with self.subTest(stage=stage):
                error = GraphError("binding_unavailable", "Unknown native preparation refusal")
                with patch.object(self.owner, stage, side_effect=error):
                    with self.assertRaises(GraphError) as failure:
                        self.directory.commit(files, expected_version=version)
                self.assertIs(failure.exception, error)
                self.assertEqual(self.journal.watermark, "1")
                self.assert_original_method()

    def test_postcommit_evidence_failure_preserves_committed_fact(self):
        files = self.files()
        version = self.directory.preview(files)["version"]
        error = OperationEvidenceError("Native write committed; evidence needs repair")
        with patch("oc_app.bootstrap.graph_change_projection.record_team_definition_commit", side_effect=error):
            with self.assertRaises(OperationEvidenceError) as failure:
                self.directory.commit(files, expected_version=version)
        self.assertIs(failure.exception, error)
        self.assertTrue(failure.exception.committed)
        self.assertEqual(self.journal.watermark, "2")
        self.assertEqual(self.owner.read(self.graph_id).definition.nodes["method-id"].description,
                         "Reviewed imported method")


if __name__ == "__main__":
    unittest.main()
