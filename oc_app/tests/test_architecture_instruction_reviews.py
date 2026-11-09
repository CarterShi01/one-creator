"""Reviewed Architecture programs retain evidence and rebind native refs."""

import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import contexture
from contexture import Role, Skill
from contexture.application.managed import GraphOwner
from contexture.core.graph.disclosure import ManagedDisclosure
from contexture.core.graph.references import format_reference
from contexture.server.managed_journal import FileJournal

from oc_app.architecture.application import compile_architecture
from oc_app.architecture.instruction_reviews import reviewed_instructions
from oc_app.bootstrap.graph_runtime import (
    GraphRuntimeConfig,
    bootstrap_graph,
    seed_graph_once,
)
from oc_app.tests.test_graph_bootstrap import LATER, Host, envelope
from oc_app.tests.test_graph_metadata import contracts, fixture
from oc_app.tests.test_graph_native import GENERATION_ONE


class ArchitectureInstructionReviewTests(unittest.TestCase):
    def test_all_23_source_pins_and_exact_same_graph_navigation(self):
        compiled, manifest = fixture()
        reviews = reviewed_instructions(compiled, manifest)
        self.assertEqual(len(reviews), 23)
        identities = dict(manifest.node_ids)
        nodes = dict(compiled.index.walk())
        expected = {
            identities["one-creator-system/hand-management/hands-control"],
            identities["one-creator-system/work-lifecycle/task-authority"],
            identities["one-creator-system/work-lifecycle/task-automation"],
        }
        refs = set()
        for ref, identity in manifest.node_ids:
            if identity not in reviews:
                continue
            node = nodes[ref]
            assert isinstance(node, (Role, Skill))
            review = reviews[identity]
            review.verify_source(node.instructions)
            parts = review.template.as_json()["parts"]
            assert isinstance(parts, list)
            refs.update(part["target_id"] for part in parts if part["kind"] == "NodeRef")
            if ref.startswith("one-creator-business"):
                self.assertEqual(parts, [{"kind": "Text", "text": node.instructions}])
        self.assertEqual(refs, expected)

    def test_explicit_shadow_has_zero_pending_reviews_and_static_bytes_unchanged(self):
        compiled, manifest = fixture()
        before = compiled.catalog(view="application", detail="definition").snapshot().as_json()
        captured = []

        def capture(*args, **kwargs):
            result = bootstrap_graph(*args, **kwargs)
            captured.append(result)
            return result

        with patch("oc_app.bootstrap.graph_runtime.bootstrap_graph", side_effect=capture):
            result = compile_architecture(
                graph_config=GraphRuntimeConfig("shadow"), graph_manifest=manifest,
                graph_contracts=contracts(), graph_review_instructions=True,
            )
        self.assertEqual(captured[0].pending_instruction_reviews, ())
        self.assertEqual(result.catalog(view="application", detail="definition").snapshot().as_json(), before)
        for node in captured[0].plan.definition.nodes.values():
            if node.kind in {"role", "skill"}:
                self.assertIsNotNone(node.instruction_template)

    def test_source_change_and_missing_manifest_refuse_new_review(self):
        compiled, manifest = fixture()
        node = dict(compiled.index.walk())["one-creator-system"]
        assert isinstance(node, Role)
        node.instructions += " Changed source."
        with self.assertRaisesRegex(ValueError, "source changed"):
            reviewed_instructions(compiled, manifest)
        compiled, manifest = fixture()
        with self.assertRaisesRegex(ValueError, "exactly cover"):
            reviewed_instructions(compiled, replace(manifest, node_ids=manifest.node_ids[:-1]))

    def test_default_static_and_parallel_review_authority_do_not_auto_accept(self):
        with patch("oc_app.architecture.instruction_reviews.reviewed_instructions",
                   side_effect=AssertionError("Static must not review or lower")):
            compile_architecture()
        with self.assertRaisesRegex(ValueError, "explicit shadow"):
            compile_architecture(graph_review_instructions=True)
        compiled, manifest = fixture()
        reviews = reviewed_instructions(compiled, manifest)
        with self.assertRaisesRegex(ValueError, "one explicit"):
            compile_architecture(
                graph_config=GraphRuntimeConfig("shadow"), graph_manifest=manifest,
                graph_contracts=replace(contracts(), instruction_reviews=reviews),
                graph_review_instructions=True,
            )

    def test_actual_approved_journal_reopen_retains_templates_and_returned_refs(self):
        compiled, manifest = fixture()
        reviews = reviewed_instructions(compiled, manifest)
        lowered = bootstrap_graph(
            compiled, dataset="architecture", config=GraphRuntimeConfig("shadow"),
            manifest=manifest, contracts=replace(contracts(), instruction_reviews=reviews),
        )
        host = Host()
        schema = json.loads((Path(contexture.__file__).parent.parent /
                             "spec/managed/schemas/managed.schema.json").read_text())
        with tempfile.TemporaryDirectory(prefix="oc-reviewed-architecture-", dir="/tmp") as directory:
            path = Path(directory) / "store"
            with FileJournal.open(path, schema=schema) as journal:
                owner = GraphOwner(journal, identities=host, admission=host,
                    authority_fence=host, approvals=host, clock=lambda: "2026-11-06T00:00:00Z")
                try:
                    seed_graph_once(owner, manifest, envelope(lowered.plan.definition), expires_at=LATER)
                finally:
                    owner.close()
            with FileJournal.open(path, schema=schema) as journal:
                owner = GraphOwner(journal, identities=host, admission=host,
                    authority_fence=host, approvals=host, clock=lambda: "2026-11-06T00:00:00Z")
                try:
                    restored = owner.read(manifest.graph_id)
                    self.assertEqual(restored.definition_digest, lowered.plan.definition_digest)
                    ids = dict(manifest.node_ids)
                    disclosure = ManagedDisclosure(plan=lowered.plan, generation_uuid=GENERATION_ONE,
                        authorized_ids=frozenset(ids.values()), current_view_evidence="1", audience="person")
                    parent = format_reference(manifest.graph_id, GENERATION_ONE,
                                              ids["one-creator-system/hand-management"])
                    child = format_reference(manifest.graph_id, GENERATION_ONE,
                                             ids["one-creator-system/hand-management/hands-control"])
                    self.assertIn("'" + child + "'", disclosure.open(parent)["instructions"])
                    for identity, review in reviews.items():
                        self.assertEqual(restored.definition.nodes[identity].instruction_template, review.template)
                finally:
                    owner.close()
