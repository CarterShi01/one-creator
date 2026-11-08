"""Architecture provenance survives shadow lowering without changing static Catalog."""

from dataclasses import replace
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import contexture
from contexture.application.managed import GraphOwner
from contexture.core.graph.canonical import thaw_json
from contexture.server import compile_disclosure_application
from contexture.server.managed_journal import FileJournal

from oc_app.architecture.application import app, compile_architecture
from oc_app.architecture.introspection import (
    ArchitectureSourceContributor, managed_node_extensions,
)
from oc_app.architecture.presentation import ARCHITECTURE_PRESENTATION
from oc_app.architecture.sources import BY_KEY, NODE_SOURCE_KEYS
from oc_app.bootstrap.graph_runtime import (
    GraphRuntimeConfig, SeedManifest, bootstrap_graph, seed_graph_once,
)
from oc_app.tests.test_graph_bootstrap import (
    Host, LATER, contracts as fixture_contracts, envelope,
)


def fixture():
    compiled = compile_disclosure_application(app)
    identities = tuple((ref, f"fixture-node-{i}") for i, (ref, _) in enumerate(compiled.index.walk()))
    manifest = SeedManifest("architecture", "oc.architecture.metadata", compiled.name,
        identities, tuple(f"fixture-prompt-{i}" for i in range(len(compiled.prompts))))
    return compiled, manifest


def contracts():
    return replace(fixture_contracts(), locale=ARCHITECTURE_PRESENTATION.default_locale)


class GraphMetadataTests(unittest.TestCase):
    def test_real_architecture_metadata_exact_sources_and_shadow_plan(self):
        compiled, manifest = fixture()
        before = compiled.catalog(view="application", detail="definition",
            contributors=(ArchitectureSourceContributor(),)).snapshot().as_json()
        metadata = managed_node_extensions(compiled, dict(manifest.node_ids))
        result = bootstrap_graph(compiled, dataset="architecture",
            config=GraphRuntimeConfig("shadow"), manifest=manifest,
            contracts=replace(contracts(), node_extensions=metadata))
        self.assertEqual(len(result.plan.definition.nodes), len(NODE_SOURCE_KEYS))
        for ref, identity in manifest.node_ids:
            expected = {"one-creator/source": {"items": [
                {"key": BY_KEY[key].key, "owner": BY_KEY[key].owner,
                 "classification": BY_KEY[key].classification, "source": BY_KEY[key].source}
                for key in NODE_SOURCE_KEYS[ref]
            ]}}
            self.assertEqual(
                thaw_json(result.plan.definition.nodes[identity].extensions),
                {"one-creator:node-catalog": expected},
            )
        self.assertEqual(before, compiled.catalog(view="application", detail="definition",
            contributors=(ArchitectureSourceContributor(),)).snapshot().as_json())

    def test_architecture_composition_captures_metadata_and_preserves_other_namespaces(self):
        _, manifest = fixture()
        first = manifest.node_ids[0][1]
        supplied = {first: {"host:note": {"text": "explicit"}}}
        captured = []

        def capture(*args, **kwargs):
            result = bootstrap_graph(*args, **kwargs)
            captured.append(result)
            return result

        with patch("oc_app.bootstrap.graph_runtime.bootstrap_graph", side_effect=capture):
            compiled = compile_architecture(graph_config=GraphRuntimeConfig("shadow"),
                graph_manifest=manifest, graph_contracts=replace(contracts(), node_extensions=supplied))
        result = captured[0]
        self.assertIs(result.compiled, compiled)
        extensions = thaw_json(result.plan.definition.nodes[first].extensions)
        assert isinstance(extensions, dict)
        self.assertEqual(extensions["host:note"], {"text": "explicit"})
        catalog_metadata = extensions["one-creator:node-catalog"]
        assert isinstance(catalog_metadata, dict)
        self.assertIn("one-creator/source", catalog_metadata)
        self.assertEqual(supplied, {first: {"host:note": {"text": "explicit"}}})
        self.assertEqual(len(result.pending_instruction_reviews), len(result.lowered.literal_inventory))

    def test_source_metadata_cannot_be_overridden_by_unreviewed_host_map(self):
        _, manifest = fixture()
        first = manifest.node_ids[0][1]
        with self.assertRaisesRegex(ValueError, "owns its captured"):
            compile_architecture(graph_config=GraphRuntimeConfig("shadow"), graph_manifest=manifest,
                graph_contracts=replace(contracts(),
                    node_extensions={first: {"one-creator:node-catalog": {}}}))

    def test_missing_or_extra_identity_does_not_drop_metadata(self):
        compiled, manifest = fixture()
        identities = dict(manifest.node_ids)
        identities.pop(next(iter(identities)))
        with self.assertRaisesRegex(ValueError, "exact stable identity coverage"):
            managed_node_extensions(compiled, identities)
        with self.assertRaisesRegex(ValueError, "exact stable identity coverage"):
            managed_node_extensions(compiled, dict(manifest.node_ids) | {"unknown": "unknown-id"})
        with self.assertRaisesRegex(ValueError, "unique stable identities"):
            managed_node_extensions(compiled, {ref: "collision" for ref, _ in manifest.node_ids})

    def test_static_default_never_captures_or_requires_managed_metadata(self):
        with patch("oc_app.architecture.introspection.managed_node_extensions",
                   side_effect=AssertionError("static must not lower")):
            compiled = compile_architecture()
        self.assertFalse(compiled.index.is_bound)
        self.assertEqual({ref for ref, _ in compiled.index.walk()}, set(NODE_SOURCE_KEYS))

    def test_real_journal_replay_preserves_metadata_without_consulting_source(self):
        compiled, manifest = fixture()
        metadata = managed_node_extensions(compiled, dict(manifest.node_ids))
        shadow = bootstrap_graph(compiled, dataset="architecture",
            config=GraphRuntimeConfig("shadow"), manifest=manifest,
            contracts=replace(contracts(), node_extensions=metadata))
        definition = shadow.lowered.definition
        schema = json.loads((Path(contexture.__file__).parent.parent /
            "spec/managed/schemas/managed.schema.json").read_text())
        host = Host()

        def owner(journal):
            return GraphOwner(journal, identities=host, admission=host, authority_fence=host,
                approvals=host, clock=lambda: "2026-11-06T00:00:00Z")

        with tempfile.TemporaryDirectory(prefix="oc-metadata-", dir="/tmp") as directory:
            path = Path(directory) / "journal"
            with FileJournal.open(path, schema=schema) as journal:
                manager = owner(journal)
                try:
                    seed_graph_once(manager, manifest, envelope(definition), expires_at=LATER)
                    self.assertEqual(journal.watermark, "1")
                finally:
                    manager.close()
            with FileJournal.open(path, schema=schema) as journal:
                manager = owner(journal)
                try:
                    with patch("oc_app.architecture.introspection.managed_node_extensions",
                               side_effect=AssertionError("replay must not recapture source")):
                        restored = manager.read(manifest.graph_id).definition
                        self.assertEqual(restored.definition_digest, definition.definition_digest)
                        for identity, expected in metadata.items():
                            self.assertEqual(thaw_json(restored.nodes[identity].extensions), expected)
                        seed_graph_once(manager, manifest, {}, expires_at=LATER)
                        self.assertEqual(journal.watermark, "1")
                finally:
                    manager.close()
