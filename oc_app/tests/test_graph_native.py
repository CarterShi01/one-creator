"""Native OC bindings use the real SDK ABI and generation lifetime."""

import asyncio
from dataclasses import replace
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

import contexture
from contexture import Contexture, Tool
from contexture.application.managed import GraphOwner
from contexture.application.managed_generation import prepare_generation
from contexture.application.managed_releases import PROJECTION_NAME, ReleaseIntentCoordinator, release_projection
from contexture.application.managed_runtime import ManagedRuntime
from contexture.application.managed_serving import LocalServingCoordinator
from contexture.core.graph.bindings import AppDependencyContract
from contexture.core.graph.canonical import freeze_json
from contexture.core.graph.errors import GraphError
from contexture.core.graph.policy import AdmissionDecision, VerifiedContext
from contexture.core.graph.references import ManagedReference
from contexture.core.principal import Principal, current_principal
from contexture.core.model import ExplicitSchemaTool
from contexture.server.application import compile_application
from contexture.server.managed_journal import FileJournal, managed_schema
from mcp.server.mcpserver.exceptions import ToolError

from oc_app.bootstrap.graph_native import (
    NativeGraphProvider, NativeTransportEvidence, capture_native_bindings, source_artifact,
)
from oc_app.bootstrap.graph_runtime import GraphRuntimeConfig, SeedManifest, bootstrap_graph
from oc_app.kernel.failures import InvalidInput
from oc_app.platform.context_storage import ContextConflict
from oc_app.tests.test_graph_bootstrap import Host, LATER


GENERATION_ONE = "00000000-0000-4000-8000-000000000001"
GENERATION_TWO = "00000000-0000-4000-8000-000000000002"


class Echo(Tool):
    def __init__(self):
        super().__init__(name="echo", description="Native fixture", read_only=True, mutable=True)
        self.observed = []

    async def invoke(self, count: int = 2):
        principal = current_principal()
        self.observed.append((count, principal))
        return {"count": count, "actor": principal.subject if principal else None}


class ExplicitEcho(ExplicitSchemaTool):
    def __init__(self):
        super().__init__(name="echo", description="Explicit proxy fixture", read_only=True,
            input_schema={"type": "object", "properties": {"count": {"type": "integer"}},
                          "required": ["count"], "additionalProperties": False})
        self.observed = []

    async def invoke(self, **arguments):
        self.observed.append(dict(arguments))
        return dict(arguments)


class ConflictEcho(Tool):
    def __init__(self):
        super().__init__(name="echo", description="Conflict fixture", read_only=True)

    async def invoke(self):
        raise ContextConflict("SECRET-stale-etag")


class InvalidEcho(Tool):
    def __init__(self):
        super().__init__(name="echo", description="Invalid input fixture", read_only=True)

    async def invoke(self):
        raise InvalidInput("SECRET-invalid-value")


class CrashEcho(Tool):
    def __init__(self):
        super().__init__(name="echo", description="Crash fixture", read_only=True)

    async def invoke(self):
        raise ValueError("SECRET-programming-failure")


def fixture(*, explicit=False, root=None):
    selected = root or (ExplicitEcho if explicit else Echo)
    compiled = compile_application(Contexture(name="native-fixture",
                                             roots=(selected,)))
    manifest = SeedManifest("runtime", "oc.runtime.fixture", "native-fixture",
                            (("echo", "node.echo"),))
    context = VerifiedContext("alice", "tenant", "1", frozenset())
    evidence = SimpleNamespace(value=NativeTransportEvidence(
        context, Principal(subject="alice", issuer="fixture"), frozenset({"node.echo"})))
    evidence.current = lambda: evidence.value
    bridge = capture_native_bindings(compiled, manifest,
        artifact_digest="sha256:" + "a" * 64, dependency=AppDependencyContract("fixture", "1"),
        evidence=evidence, compiler_build="native-fixture")
    result = bootstrap_graph(compiled, dataset="runtime", config=GraphRuntimeConfig("shadow"),
                             manifest=manifest, contracts=bridge.contracts)
    return compiled, result.plan, bridge, evidence, context


async def prepare(plan, bridge, generation=GENERATION_ONE):
    return await prepare_generation(plan, graph_id="oc.runtime.fixture", revision="1",
        generation_uuid=generation, adapters=bridge.preparation)


class NativeGraphTests(unittest.IsolatedAsyncioTestCase):
    async def test_context_conflict_becomes_stable_revision_conflict(self):
        _, plan, bridge, _, context = fixture(root=ConflictEcho)
        async with bridge.channels.lifespan():
            generation = await prepare(plan, bridge)
            async with generation.lease() as handles:
                with self.assertRaises(GraphError) as failure:
                    await bridge.execution[0].adapter.call(
                        plan.bindings["node.echo"], freeze_json({}),
                        context, handles["node.echo"],
                    )
                self.assertEqual(failure.exception.code, "revision_conflict")
                self.assertNotIn("SECRET", str(failure.exception))
            await generation.retire()

    async def test_business_value_refusal_becomes_schema_invalid(self):
        _, plan, bridge, _, context = fixture(root=InvalidEcho)
        async with bridge.channels.lifespan():
            generation = await prepare(plan, bridge)
            async with generation.lease() as handles:
                with self.assertRaises(GraphError) as failure:
                    await bridge.execution[0].adapter.call(
                        plan.bindings["node.echo"], freeze_json({}),
                        context, handles["node.echo"],
                    )
                self.assertEqual(failure.exception.code, "schema_invalid")
                self.assertNotIn("SECRET", str(failure.exception))
            await generation.retire()

    async def test_unknown_value_error_remains_an_internal_tool_failure(self):
        _, plan, bridge, _, context = fixture(root=CrashEcho)
        async with bridge.channels.lifespan():
            generation = await prepare(plan, bridge)
            async with generation.lease() as handles:
                with self.assertRaises(ToolError) as failure:
                    await bridge.execution[0].adapter.call(
                        plan.bindings["node.echo"], freeze_json({}),
                        context, handles["node.echo"],
                    )
                self.assertNotIn("SECRET", str(failure.exception))
            await generation.retire()

    async def test_real_explicit_schema_binding_without_coercion_or_defaults(self):
        compiled, plan, bridge, _, context = fixture(explicit=True)
        tool = dict(compiled.index.walk())["echo"]
        assert isinstance(tool, ExplicitEcho)
        self.assertEqual(plan.bindings["node.echo"].entry.abi, "oc-explicit-schema-binding/v1")
        async with bridge.channels.lifespan():
            generation = await prepare(plan, bridge)
            async with generation.lease() as handles:
                adapter = bridge.execution[0].adapter
                result = await adapter.call(plan.bindings["node.echo"], freeze_json({"count": 3}),
                                            context, handles["node.echo"])
                self.assertEqual(result, {"count": 3})
                for invalid in ({}, {"count": "3"}, {"count": 3, "extra": True}):
                    with self.assertRaises(ToolError):
                        await adapter.call(plan.bindings["node.echo"], freeze_json(invalid),
                                           context, handles["node.echo"])
            await generation.retire()
        self.assertEqual(tool.observed, [{"count": 3}])

    async def test_native_schema_drift_refuses_prepare_and_call_before_body(self):
        for explicit in (False, True):
            with self.subTest(explicit=explicit):
                compiled, plan, bridge, _, context = fixture(explicit=explicit)
                async with bridge.channels.lifespan():
                    generation = await prepare(plan, bridge)
                    compiled.index.binding_of("echo").schema["description"] = "changed after capture"
                    async with generation.lease() as handles:
                        with self.assertRaises(GraphError) as failure:
                            await bridge.execution[0].adapter.call(plan.bindings["node.echo"],
                                freeze_json({"count": 3}), context, handles["node.echo"])
                        self.assertEqual(failure.exception.code, "binding_contract_invalid")
                    with self.assertRaises(GraphError):
                        await prepare(plan, bridge, GENERATION_TWO)
                    self.assertEqual(bridge.channels.borrowers, 1)
                    await generation.retire()
                    self.assertEqual(bridge.channels.borrowers, 0)

    async def test_real_native_binding_defaults_and_identity_without_prepare_execution(self):
        compiled, plan, bridge, evidence, context = fixture()
        tool = dict(compiled.index.walk())["echo"]
        assert isinstance(tool, Echo)
        self.assertEqual(tool.observed, [])
        self.assertIsNone(current_principal())
        async with bridge.channels.lifespan():
            generation = await prepare(plan, bridge)
            self.assertEqual(tool.observed, [])
            self.assertEqual(bridge.channels.borrowers, 1)
            async with generation.lease() as handles:
                result = await bridge.execution[0].adapter.call(
                    plan.bindings["node.echo"], freeze_json({}), context, handles["node.echo"])
                self.assertEqual(result, {"count": 2, "actor": "alice"})
                self.assertEqual(tool.observed, [(2, evidence.value.principal)])
                self.assertIsNone(current_principal())
            await generation.retire()
            self.assertEqual(bridge.channels.borrowers, 0)
        self.assertFalse(bridge.channels.active)

    async def test_two_generations_borrow_without_premature_host_close(self):
        _, plan, bridge, _, context = fixture()
        async with bridge.channels.lifespan():
            first = await prepare(plan, bridge)
            second = await prepare(plan, bridge, GENERATION_TWO)
            self.assertEqual(bridge.channels.borrowers, 2)
            async with first.lease():
                retirement = asyncio.create_task(first.retire())
                await asyncio.sleep(0)
                self.assertFalse(retirement.done())
                self.assertTrue(bridge.channels.active)
                self.assertEqual(bridge.channels.borrowers, 2)
            await retirement
            self.assertEqual(bridge.channels.borrowers, 1)
            async with second.lease() as handles:
                result = await bridge.execution[0].adapter.call(
                    plan.bindings["node.echo"], freeze_json({"count": 3}), context, handles["node.echo"])
                assert isinstance(result, dict)
                self.assertEqual(result["count"], 3)
            await second.retire()
            self.assertEqual(bridge.channels.borrowers, 0)

    async def test_missing_current_evidence_and_retired_borrow_refuse_before_body(self):
        compiled, plan, bridge, evidence, context = fixture()
        tool = dict(compiled.index.walk())["echo"]
        assert isinstance(tool, Echo)
        async with bridge.channels.lifespan():
            generation = await prepare(plan, bridge)
            async with generation.lease() as handles:
                handle = handles["node.echo"]
                evidence.value = replace(evidence.value, selection=frozenset())
                with self.assertRaises(GraphError):
                    await bridge.execution[0].adapter.call(
                        plan.bindings["node.echo"], freeze_json({}), context, handle)
                evidence.value = replace(evidence.value, selection=frozenset({"node.echo"}),
                                         context=replace(context, authority_revision="2"))
                with self.assertRaises(GraphError):
                    await bridge.execution[0].adapter.call(
                        plan.bindings["node.echo"], freeze_json({}), context, handle)
            await generation.retire()
            evidence.value = replace(evidence.value, context=context)
            with self.assertRaises(GraphError):
                await bridge.execution[0].adapter.call(
                    plan.bindings["node.echo"], freeze_json({}), context, handle)
            self.assertEqual(tool.observed, [])

    async def test_prepare_without_host_lifespan_does_not_execute_or_leak_borrow(self):
        compiled, plan, bridge, _, _ = fixture()
        with self.assertRaisesRegex(RuntimeError, "not serving"):
            await prepare(plan, bridge)
        self.assertEqual(bridge.channels.borrowers, 0)
        tool = dict(compiled.index.walk())["echo"]
        assert isinstance(tool, Echo)
        self.assertEqual(tool.observed, [])

    async def test_cancelled_host_shutdown_waits_for_real_generation_lease(self):
        _, plan, bridge, _, _ = fixture()
        lifespan = bridge.channels.lifespan()
        await lifespan.__aenter__()
        generation = await prepare(plan, bridge)
        lease = generation.lease()
        await lease.__aenter__()
        shutdown = asyncio.create_task(lifespan.__aexit__(None, None, None))
        await asyncio.sleep(0)
        self.assertFalse(shutdown.done())
        self.assertFalse(bridge.channels.active)
        shutdown.cancel()
        await asyncio.sleep(0)
        self.assertFalse(shutdown.done())
        retirement = asyncio.create_task(generation.retire())
        await asyncio.sleep(0)
        self.assertFalse(retirement.done())
        self.assertEqual(bridge.channels.borrowers, 1)
        await lease.__aexit__(None, None, None)
        await retirement
        with self.assertRaises(asyncio.CancelledError):
            await shutdown
        self.assertEqual(bridge.channels.borrowers, 0)

    async def test_real_journal_commit_release_swap_and_stale_ref_with_native_sdk(self):
        compiled, plan, bridge, evidence, _ = fixture()
        host = Host()
        evidence.value = replace(evidence.value, context=host.current(),
                                 principal=Principal(subject="actor", issuer="fixture"))

        class Authority:
            allowed = True

            async def verify(self, request):
                return AdmissionDecision(self.allowed, host.current().authority_revision,
                                         frozenset(request.current_index.definition.nodes))

        authority = Authority()
        schema = managed_schema()
        with tempfile.TemporaryDirectory(prefix="oc-native-release-") as directory:
            with FileJournal.open(Path(directory) / "store", schema=schema) as journal:
                owner = GraphOwner(journal, identities=host, admission=host, authority_fence=host,
                    approvals=host, clock=lambda: "2026-11-06T00:00:00Z",
                    projections={PROJECTION_NAME: release_projection()})
                seed = {"schema": "contexture.bootstrap/v1", "graph_id": "oc.runtime.fixture",
                    "expected_revision": "0", "seed": {"inline": plan.definition.as_json()},
                    "approval_ref": "approved", "idempotency_key": "seed",
                    "reason": "explicit fixture seed", "correlation_id": "trace"}
                owner.commit_bootstrap(owner.preview_bootstrap(seed, expires_at=LATER))
                provider = NativeGraphProvider(graph_id="oc.runtime.fixture", bridge=bridge)
                intents = ReleaseIntentCoordinator(owner, manifests=provider)

                def release(epoch):
                    snapshot = owner.read("oc.runtime.fixture")
                    current = provider.compile(snapshot)
                    return intents.request({"schema": "contexture.release-request/v1",
                        "graph_id": "oc.runtime.fixture", "target_id": "service",
                        "revision": snapshot.revision, "definition_digest": snapshot.definition_digest,
                        "manifest_digest": current.manifest.manifest_digest,
                        "expected_desired_epoch": str(epoch), "idempotency_key": "release-" + str(epoch),
                        "policy": "exact", "reason": "fixture release", "approval_ref": "approved"})

                async with bridge.channels.lifespan():
                    coordinator = LocalServingCoordinator(owner, graph_id="oc.runtime.fixture",
                        target_id="service", instance_id="local", boot_id=GENERATION_TWO,
                        provider=provider)
                    runtime = ManagedRuntime(coordinator, contexts=host, authority=authority,
                                             adapters=bridge.execution)
                    try:
                        release(0)
                        first = await coordinator.prepare(attempt_id=GENERATION_ONE,
                                                          generation_id=GENERATION_ONE)
                        self.assertEqual(first.status, "local_observed")
                        old_ref = str(ManagedReference("oc.runtime.fixture", GENERATION_ONE, "node.echo"))
                        async with runtime.request() as old:
                            invoked = await old.invoke_read_only(old_ref)
                            assert isinstance(invoked, dict)
                            self.assertEqual(invoked["actor"], "actor")
                            transaction = {"schema": "contexture.transaction/v1",
                                "graph_id": "oc.runtime.fixture", "base_revision": "1",
                                "idempotency_key": "rename", "reason": "accepted dynamic rename",
                                "correlation_id": "trace", "commands": [
                                    {"op": "rename_node", "node_id": "node.echo", "new_name": "renamed"},
                                    {"op": "create_node", "node": {"node_id": "node.dynamic",
                                        "kind": "skill", "name": "dynamic", "description": "Accepted procedure",
                                        "instructions": "New journal-owned instructions"}},
                                    {"op": "add_root", "node_id": "node.dynamic", "plane": "model",
                                        "position": 1}]}
                            owner.commit(owner.preview(transaction, expires_at=LATER))
                            release(1)
                            second = await coordinator.prepare(attempt_id=GENERATION_TWO,
                                                               generation_id=GENERATION_TWO)
                            self.assertEqual(second.status, "local_observed")
                            retained = await old.invoke_read_only(old_ref)
                            assert isinstance(retained, dict)
                            self.assertEqual(retained["count"], 2)
                        async with runtime.request() as current:
                            with self.assertRaises(GraphError):
                                await current.invoke_read_only(old_ref)
                            new_ref = str(ManagedReference("oc.runtime.fixture", GENERATION_TWO, "node.echo"))
                            invoked = await current.invoke_read_only(new_ref, {"count": 7})
                            assert isinstance(invoked, dict)
                            self.assertEqual(invoked["count"], 7)
                            discovered = await current.discover()
                            assert isinstance(discovered, dict)
                            self.assertEqual([skill["name"] for skill in discovered["skills"]], ["dynamic"])
                            skill_ref = str(ManagedReference("oc.runtime.fixture", GENERATION_TWO, "node.dynamic"))
                            opened = await current.open(skill_ref)
                            assert isinstance(opened, dict)
                            self.assertEqual(opened["instructions"], "New journal-owned instructions")
                            self.assertEqual(owner.read("oc.runtime.fixture").definition.nodes["node.echo"].name,
                                             "renamed")
                        authority.allowed = False
                        with self.assertRaises(GraphError):
                            async with runtime.request():
                                self.fail("revoked actor admitted")
                    finally:
                        await coordinator.shutdown()
                        owner.close()
                self.assertEqual(bridge.channels.borrowers, 0)
                tool = dict(compiled.index.walk())["echo"]
                assert isinstance(tool, Echo)
                self.assertEqual([count for count, _ in tool.observed], [2, 2, 7])


class ArtifactTests(unittest.TestCase):
    def test_artifact_attests_bytes_and_dependency_labels(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "artifact"
            path.write_bytes(b"first")
            first = source_artifact({"source": path})
            self.assertEqual(first, source_artifact({"source": path}))
            self.assertNotEqual(first, source_artifact({"dependency": path}))
            path.write_bytes(b"second")
            self.assertNotEqual(first, source_artifact({"source": path}))
        with self.assertRaises(ValueError):
            source_artifact({})
