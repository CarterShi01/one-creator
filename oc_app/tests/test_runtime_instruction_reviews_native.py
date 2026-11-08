"""Parent-runner-only native persistence tests, not production acceptance.

All original 141 programs and three owned additions use reviewed templates.
An independent fixture authority approves the exact seed for persistence and
generation rebinding tests, not as production source adoption.
Real cold ApplicationServices are retained. Only outbound connection lifecycle
objects and binding-closure/authorization evidence are explicit test fixtures.
No business Tools are invoked.
"""

import json
import os
import unittest
from pathlib import Path
from unittest.mock import patch

import contexture
from contexture.application.managed import GraphOwner
from contexture.application.managed_releases import (
    PROJECTION_NAME,
    ReleaseIntentCoordinator,
    release_projection,
)
from contexture.application.managed_runtime import ManagedRuntime
from contexture.application.managed_serving import LocalServingCoordinator
from contexture.core.graph.errors import GraphError
from contexture.core.graph.policy import AdmissionDecision
from contexture.core.graph.references import ManagedReference
from contexture.server.managed_journal import FileJournal

from oc_app.bootstrap.graph_native import NativeGraphProvider
from oc_app.bootstrap.graph_runtime import seed_graph_once
from oc_app.bootstrap.runtime_instruction_reviews import (
    review_inventory,
    reviewed_instructions,
)
from oc_app.tests.test_graph_bootstrap import LATER, Host, envelope
from oc_app.tests.test_graph_native import GENERATION_ONE, GENERATION_TWO
from oc_app.tests.test_runtime_instruction_reviews import (
    cold_runtime,
    cold_shadow,
)


def native_root(test_name):
    configured = os.environ.get("OC_RUNTIME_REVIEW_NATIVE_STORAGE")
    if configured is None:
        raise RuntimeError("Native parent runner must supply OC_RUNTIME_REVIEW_NATIVE_STORAGE; never skip")
    root = Path(configured).resolve()
    if os.name != "posix" or not root.is_relative_to(Path("/tmp")):
        raise RuntimeError("Native parent runner must provide local Linux /tmp storage, never repository/9p")
    return root / test_name


def native_fixture(test_name):
    root = native_root(test_name)
    # No lifespan method: these are explicitly test-only outbound connections,
    # not fake application services or a second capability roster.
    compiled, manifest, catalog = cold_runtime(
        storage_root=str(root / "storage"),
        gateway=object(), plan_lease_refresher=object(),
    )
    inventory = review_inventory(compiled, manifest)
    result, bridge = cold_shadow(compiled, manifest, catalog, inventory.reviews)
    return root, compiled, manifest, catalog, inventory, result, bridge


def journal_schema():
    return json.loads(
        (Path(contexture.__file__).parent.parent / "spec/managed/schemas/managed.schema.json").read_text(),
    )


def fixture_owner(journal, host, bindings):
    return GraphOwner(
        journal, identities=host, admission=host, authority_fence=host,
        approvals=host, clock=lambda: "2026-11-06T00:00:00Z",
        publication_contracts={
            node_id: binding.publication_contract for node_id, binding in bindings.items()
        },
        projections={PROJECTION_NAME: release_projection()},
    )


class RuntimeInstructionReviewNativeTests(unittest.IsolatedAsyncioTestCase):
    async def test_exact_approved_seed_reopens_all_144_templates_and_zero_review_gaps(self):
        root, compiled, manifest, _, inventory, result, _ = native_fixture("reopen")
        self.assertEqual(result.pending_instruction_reviews, ())
        self.assertEqual(len(inventory.reviews), 144)
        host = Host()
        with patch("sqlite3.connect", side_effect=AssertionError("No business SQL")):
            with FileJournal.open(root / "journal", schema=journal_schema()) as journal:
                owner = fixture_owner(journal, host, result.plan.bindings)
                try:
                    seed_graph_once(
                        owner, manifest, envelope(result.plan.definition), expires_at=LATER,
                    )
                    accepted = owner.read(manifest.graph_id)
                    self.assertEqual(accepted.definition_digest, result.plan.definition_digest)
                finally:
                    owner.close()
            with FileJournal.open(root / "journal", schema=journal_schema()) as journal:
                owner = fixture_owner(journal, host, result.plan.bindings)
                try:
                    restored = owner.read(manifest.graph_id)
                    self.assertEqual(restored.definition_digest, result.plan.definition_digest)
                    self.assertEqual(len(restored.definition.nodes), 480)
                    for identity, review in inventory.reviews.items():
                        self.assertEqual(restored.definition.nodes[identity].instruction_template, review.template)
                    self.assertEqual(reviewed_instructions(compiled, manifest), inventory.reviews)
                finally:
                    owner.close()
        self.assertFalse(compiled.index.channels.services.storage_runtime.relational.path.exists())

    async def test_native_releases_rebind_refs_and_preserve_locked_authored_nodes(self):
        root, compiled, manifest, _, inventory, result, bridge = native_fixture("generations")
        ids = dict(manifest.node_ids)
        host = Host()
        extra_id = "fixture-new-reviewed-skill"

        class FixtureAuthority:
            async def verify(self, request):
                return AdmissionDecision(
                    True, host.current().authority_revision,
                    frozenset(request.current_index.definition.nodes),
                )

        with patch("sqlite3.connect", side_effect=AssertionError("No business SQL")), \
             FileJournal.open(root / "journal", schema=journal_schema()) as journal:
            owner = fixture_owner(journal, host, result.plan.bindings)
            provider = NativeGraphProvider(graph_id=manifest.graph_id, bridge=bridge)
            intents = ReleaseIntentCoordinator(owner, manifests=provider)

            def release(epoch):
                snapshot = owner.read(manifest.graph_id)
                plan = provider.compile(snapshot)
                return intents.request({
                    "schema": "contexture.release-request/v1",
                    "graph_id": manifest.graph_id, "target_id": "fixture-service",
                    "revision": snapshot.revision, "definition_digest": snapshot.definition_digest,
                    "manifest_digest": plan.manifest.manifest_digest,
                    "expected_desired_epoch": str(epoch), "idempotency_key": "fixture-release-" + str(epoch),
                    "policy": "exact", "reason": "Local reviewed fixture release, not production adoption",
                    "approval_ref": "approved",
                })

            coordinator = None
            try:
                seed_graph_once(owner, manifest, envelope(result.plan.definition), expires_at=LATER)
                async with bridge.channels.lifespan():
                    coordinator = LocalServingCoordinator(
                        owner, graph_id=manifest.graph_id, target_id="fixture-service",
                        instance_id="runtime-review-fixture", boot_id=GENERATION_TWO, provider=provider,
                    )
                    runtime = ManagedRuntime(
                        coordinator, contexts=host, authority=FixtureAuthority(), adapters=bridge.execution,
                    )
                    try:
                        release(0)
                        first = await coordinator.prepare(attempt_id=GENERATION_ONE, generation_id=GENERATION_ONE)
                        self.assertEqual(first.status, "local_observed")
                        parent_id = ids["work/planning"]
                        target_id = ids["work/planning/plan-work"]
                        old_parent = str(ManagedReference(manifest.graph_id, GENERATION_ONE, parent_id))
                        old_target = str(ManagedReference(manifest.graph_id, GENERATION_ONE, target_id))
                        async with runtime.request() as old:
                            initial = await old.open(old_parent)
                            assert isinstance(initial, dict)
                            self.assertIn("'" + old_target + "'", initial["instructions"])
                            watermark = journal.watermark
                            with self.assertRaises(GraphError) as protected:
                                owner.preview({
                                    "schema": "contexture.transaction/v1",
                                    "graph_id": manifest.graph_id, "base_revision": "1",
                                    "idempotency_key": "fixture-rename-and-new-skill",
                                    "reason": "Approval must not bypass authored creation locks",
                                    "approval_ref": "approved", "correlation_id": "fixture-review-generation",
                                    "commands": [
                                        {"op": "rename_node", "node_id": target_id, "new_name": "reviewed-planning"},
                                        {"op": "create_node", "node": {
                                            "node_id": extra_id, "kind": "skill", "name": "new-reviewed-skill",
                                            "description": "Explicit local fixture Skill",
                                            "instruction_template": {"parts": [
                                                {"kind": "Text", "text": "Follow "},
                                                {"kind": "NodeRef", "target_id": target_id},
                                            ]},
                                        }},
                                        {"op": "attach_node", "node_id": extra_id, "target": {
                                            "parent_id": parent_id, "slot": "skills", "position": 5,
                                        }},
                                    ],
                                }, expires_at=LATER)
                            self.assertEqual(protected.exception.code, "mutation_protected")
                            self.assertEqual(journal.watermark, watermark)
                            self.assertEqual(owner.read(manifest.graph_id).definition_digest,
                                             result.plan.definition_digest)
                            release(1)
                            second = await coordinator.prepare(attempt_id=GENERATION_TWO, generation_id=GENERATION_TWO)
                            self.assertEqual(second.status, "local_observed")
                            retained = await old.open(old_parent)
                            self.assertEqual(retained, initial)
                        async with runtime.request() as current:
                            with self.assertRaises(GraphError):
                                await current.open(old_parent)
                            new_parent = str(ManagedReference(manifest.graph_id, GENERATION_TWO, parent_id))
                            new_target = str(ManagedReference(manifest.graph_id, GENERATION_TWO, target_id))
                            opened = await current.open(new_parent)
                            assert isinstance(opened, dict)
                            self.assertIn("'" + new_target + "'", opened["instructions"])
                            self.assertNotIn(old_target, opened["instructions"])
                            with self.assertRaises(GraphError):
                                await current.open(str(ManagedReference(
                                    manifest.graph_id, GENERATION_TWO, extra_id)))
                            target = await current.open(new_target)
                            assert isinstance(target, dict)
                            self.assertEqual(target["name"], "plan-work")
                            stored = owner.read(manifest.graph_id)
                            self.assertEqual(stored.revision, "1")
                            self.assertNotIn(extra_id, stored.definition.nodes)
                            self.assertEqual(stored.definition.nodes[parent_id].instruction_template,
                                             inventory.reviews[parent_id].template)
                            self.assertEqual(result.pending_instruction_reviews, ())
                    finally:
                        await coordinator.shutdown()
            finally:
                owner.close()
        self.assertFalse(bridge.channels.active)
        self.assertEqual(bridge.channels.borrowers, 0)
        self.assertFalse(compiled.index.channels.services.storage_runtime.relational.path.exists())


if __name__ == "__main__":
    unittest.main()
