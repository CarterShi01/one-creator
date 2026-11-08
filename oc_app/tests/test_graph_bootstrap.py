"""WP12 local seam: native WSL Python with sibling Contexture on PYTHONPATH."""

from contextlib import contextmanager
from dataclasses import replace
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import contexture
from contexture import Contexture, Role, Skill, Tool
from contexture.server.application import compile_application, compile_disclosure_application
from contexture.application.managed import GraphOwner
from contexture.application.managed_runtime import ManagedRuntime
from contexture.core.graph.bindings import AppDependencyContract, RegistryGeneration
from contexture.core.graph.errors import GraphError
from contexture.core.graph.policy import AdmissionDecision, VerifiedApproval, VerifiedContext
from contexture.server.managed_journal import FileJournal

from oc_app.bootstrap.graph_runtime import (
    GraphRuntimeConfig, LoweringContracts, SeedManifest, TrustedManagedAdapter,
    bootstrap_graph, seed_graph_once,
)

LATER = "2026-11-06T01:00:00Z"


class Host:
    """Test-only authority, never a production bootstrap default."""
    def current(self):
        return VerifiedContext("actor", "tenant", "1", frozenset({"graph.bootstrap", "graph.roots"}))

    def actor_ref(self, context):
        return "tenant:actor"

    @contextmanager
    def hold(self, context):
        yield

    def decide(self, request):
        return AdmissionDecision(True, "1", frozenset((*request.impact, *request.reference_targets)))

    def verify(self, context, reference, subject_digest, now):
        return VerifiedApproval("actor", "tenant", "1", subject_digest, LATER)


def compiled(disclosure=True):
    class Root(Role):
        def __init__(self):
            super().__init__(name="root", description="Root", instructions="literal root/procedure",
                skills=[Skill(name="procedure", description="Procedure", instructions="unchanged")])
    app = Contexture(name="fixture", roots=(Root,))
    return (compile_disclosure_application if disclosure else compile_application)(app)


def manifest(dataset="architecture"):
    return SeedManifest(dataset, "oc." + dataset + ".test", "fixture",
                        (("root", "stable-root"), ("root/procedure", "stable-procedure")))


def contracts(disclosure=True):
    return LoweringContracts(None if disclosure else RegistryGeneration(build="empty", registrations=[]),
        {}, AppDependencyContract("fixture", "1"), "compiler-v1", "fixture", (), "en",
        "sha256:" + "a" * 64 if disclosure else None)


def shadow(c=None, m=None, disclosure=True):
    return bootstrap_graph(c or compiled(disclosure), dataset="architecture" if disclosure else "runtime",
        config=GraphRuntimeConfig("shadow"), manifest=m or manifest("architecture" if disclosure else "runtime"),
        contracts=contracts(disclosure))


def envelope(definition):
    return {"schema": "contexture.bootstrap/v1", "graph_id": definition.graph_id,
        "expected_revision": "0", "seed": {"inline": definition.as_json()}, "approval_ref": "approved",
        "idempotency_key": "seed-test", "reason": "approved local fixture", "correlation_id": "trace"}


class GraphBootstrapTests(unittest.TestCase):
    def test_static_identity_and_explicit_opt_in(self):
        c = compiled()
        self.assertIs(bootstrap_graph(c, dataset="architecture").compiled, c)
        self.assertIsNone(bootstrap_graph(c, dataset="architecture").lowered)
        for mode in ("", "auto", "memory", "Managed", None):
            with self.assertRaises(ValueError):
                GraphRuntimeConfig(mode)
        with self.assertRaises(ValueError):
            bootstrap_graph(c, dataset="architecture", manifest=manifest())
        with self.assertRaises(ValueError):
            bootstrap_graph(c, dataset="architecture", config=GraphRuntimeConfig("shadow"))

    def test_shadow_exact_ids_literals_no_effects(self):
        c = compiled()
        before = [(ref, node.instructions) for ref, node in c.index.walk()]
        with patch.object(GraphOwner, "commit_bootstrap", side_effect=AssertionError("write")), \
             patch.object(FileJournal, "open", side_effect=AssertionError("journal")), \
             patch.object(Tool, "invoke", side_effect=AssertionError("business invocation")):
            result = shadow(c)
        self.assertIs(result.compiled, c)
        self.assertEqual(list(result.plan.index.preorder), ["stable-root", "stable-procedure"])
        self.assertEqual(before, [(ref, node.instructions) for ref, node in c.index.walk()])
        self.assertTrue(all(i.status == "unreviewed" for i in result.lowered.literal_inventory))
        self.assertEqual(result.lowered.literal_inventory[0].original_text, "literal root/procedure")

    def test_runtime_shadow_is_bound_not_architecture(self):
        result = shadow(disclosure=False)
        self.assertEqual(result.plan.definition.mode, "runtime")
        self.assertEqual(result.plan.definition.graph_id, "oc.runtime.test")
        with self.assertRaises(GraphError):
            shadow(compiled(False), manifest())

    def test_manifest_coverage_and_dataset_separation(self):
        c = compiled()
        for bad in (replace(manifest(), node_ids=(("root", "stable-root"),)),
                    replace(manifest(), node_ids=(("root", "same"), ("root/procedure", "same"))),
                    replace(manifest(), graph_id="oc.runtime.test"), manifest("runtime")):
            with self.assertRaises(ValueError):
                shadow(c, bad)

    def test_custom_semantics_refused_not_flattened(self):
        class Custom(Role):
            def __init__(self):
                super().__init__(name="root", description="custom", instructions="custom")

            def compile(self, *args, **kwargs):
                raise AssertionError("must not execute custom compiler")
        c = compile_disclosure_application(Contexture(name="fixture", roots=(Custom,)))
        m = replace(manifest(), node_ids=(("root", "stable-root"),))
        with self.assertRaises(GraphError) as raised:
            shadow(c, m)
        self.assertEqual(raised.exception.code, "static_lowering_invalid")

    def test_managed_requires_real_ports(self):
        with self.assertRaises(ValueError):
            bootstrap_graph(compiled(), dataset="architecture", config=GraphRuntimeConfig("managed"),
                manifest=manifest(), adapter=SimpleNamespace(owner=object(), runtime=object()))

    def test_service_static_equivalence_and_shadow_uses_same_compilation(self):
        # Exercise the actual composition function without business repositories,
        # transport listeners, outbound connections or duplicate compilation.
        from oc_app.bootstrap import service
        from oc_app.bootstrap.graph_runtime import GraphBootstrapResult
        c = SimpleNamespace(index=SimpleNamespace(channels=SimpleNamespace(services=object())))
        surface = SimpleNamespace(server=object(), application=object(), transport={})
        opts = SimpleNamespace(transport="streamable-http", auth=None)
        with patch.object(service.OpenVikingConfig, "from_env"), \
             patch.object(service, "OpenVikingStore"), \
             patch("oc_app.bootstrap.storage.configure_storage", return_value=(object(), object())), \
             patch.object(service, "compile_application", return_value=c) as compiler, \
             patch.object(service, "build_mcp_surface", return_value=surface) as build_surface, \
             patch.object(service, "build_http_api", return_value=object()), \
             patch.object(service, "transport_security", return_value=object()):
            host = service.build_service_host(opts)
            self.assertIs(host.compiled, c)
            self.assertIs(host.server, surface.server)
            compiler.assert_called_once()
            build_surface.assert_called_once_with(c, opts, locale=None)
            compiler.reset_mock()
            build_surface.reset_mock()
            with patch("oc_app.bootstrap.graph_runtime.bootstrap_graph",
                       return_value=GraphBootstrapResult(c, "shadow")) as seam:
                host = service.build_service_host(opts, graph_config=GraphRuntimeConfig("shadow"))
                self.assertIs(host.compiled, c)
                self.assertIs(seam.call_args.args[0], c)
                compiler.assert_called_once()
                build_surface.assert_called_once_with(c, opts, locale=None)

    def test_real_journal_exact_seed_restart_never_reseed_and_real_ports(self):
        schema = json.loads((Path(contexture.__file__).parent.parent /
                             "spec/managed/schemas/managed.schema.json").read_text())
        lowered = shadow().lowered
        host = Host()
        def owner(journal):
            return GraphOwner(journal, identities=host, admission=host, authority_fence=host,
                              approvals=host, clock=lambda: "2026-11-06T00:00:00Z")
        with tempfile.TemporaryDirectory(prefix="oc-wp12-", dir="/tmp") as temp:
            path = Path(temp) / "journal"
            with FileJournal.open(path, schema=schema) as journal:
                manager = owner(journal)
                wrong = replace(manifest(), node_ids=(("root", "wrong"), ("root/procedure", "stable-procedure")))
                with self.assertRaises(ValueError):
                    seed_graph_once(manager, wrong, envelope(lowered.definition), expires_at=LATER)
                self.assertEqual(journal.watermark, "0")
                seed_graph_once(manager, manifest(), envelope(lowered.definition), expires_at=LATER)
                self.assertEqual(journal.watermark, "1")
                expected = manager.export(manifest().graph_id)
                manager.close()
            with FileJournal.open(path, schema=schema) as journal:
                manager = owner(journal)
                with patch.object(manager, "preview_bootstrap", side_effect=AssertionError("reseed")):
                    seed_graph_once(manager, manifest(), {}, expires_at=LATER)
                    self.assertEqual(journal.watermark, "1")
                    self.assertEqual(manager.export(manifest().graph_id), expected)
                    runtime = ManagedRuntime(SimpleNamespace(graph_id=manifest().graph_id),
                                             contexts=host, authority=host, adapters=())
                    calls = []
                    target = object()
                    class Adapter:
                        owner = manager
                        def activate(self, **kwargs):
                            calls.append(kwargs)
                            return target
                    adapter = Adapter()
                    adapter.runtime = runtime
                    result = bootstrap_graph(compiled(), dataset="architecture",
                        config=GraphRuntimeConfig("managed"), manifest=manifest(), adapter=adapter)
                    self.assertIs(result.managed, target)
                    self.assertIs(calls[0]["owner"], manager)
                    self.assertIs(calls[0]["runtime"], runtime)
                    trusted = TrustedManagedAdapter(manager, runtime, lambda **ports:
                        SimpleNamespace(build_mcp_surface=lambda *a, **k: ports))
                    serving = bootstrap_graph(compiled(), dataset="architecture",
                        config=GraphRuntimeConfig("managed"), manifest=manifest(), adapter=trusted)
                    self.assertIs(serving.managed.build_mcp_surface()["runtime"], runtime)
                    self.assertEqual(journal.watermark, "1")
                    runtime._coordinator.graph_id = "oc.runtime.wrong"
                    with self.assertRaises(ValueError):
                        bootstrap_graph(compiled(), dataset="architecture", config=GraphRuntimeConfig("managed"),
                                        manifest=manifest(), adapter=adapter)
                manager.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)