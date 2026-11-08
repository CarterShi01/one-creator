"""Immutable installer provenance must not masquerade as a live Team version."""

import json
import tempfile
import unittest
from pathlib import Path

from distribution.bundle.service import ReleaseCatalog, ReleaseCorrupt
from distribution.package.build_release import build, check
from distribution.resolve.release_resolver import _digest

ROOT = Path(__file__).resolve().parents[2]


class DistributionBootstrapVersionTests(unittest.TestCase):
    def test_runtime_and_architecture_packages_preserve_exact_source_without_team_content(self):
        with tempfile.TemporaryDirectory(prefix="oc-bootstrap-versions-") as directory:
            out = Path(directory)
            source = ROOT / ".gen" / "oc-app-capability-manifest.v2.json"
            for profile in ("runtime", "architecture"):
                for target in ("claude-code", "codex"):
                    with self.subTest(profile=profile, target=target):
                        manifest = build(target, out, source, profile=profile)
                        name = target if profile == "runtime" else target + "-architecture"
                        release = ReleaseCatalog(out).resolve(name)
                        artifact = release.artifact_bytes()
                        self.assertEqual(manifest["bootstrap_source"]["profile"], profile)
                        self.assertEqual(manifest["bootstrap_source"]["capability_manifest_digest"],
                                         json.loads(source.read_text())["content_digest"])
                        self.assertNotIn("profile_graph_version", manifest["bootstrap_source"])
                        self.assertTrue(check([target], out, source, profile=profile))
                        self.assertEqual(ReleaseCatalog(out).by_digest(
                            manifest["tar_digest"]).artifact_bytes(), artifact)

    def test_outer_version_or_source_drift_cannot_relabel_an_old_artifact(self):
        with tempfile.TemporaryDirectory(prefix="oc-bootstrap-drift-") as directory:
            out = Path(directory)
            manifest = build("codex", out, ROOT / ".gen" / "oc-app-capability-manifest.v2.json")
            path = out / "codex.manifest.json"
            for field in ("version", "bootstrap_source"):
                with self.subTest(field=field):
                    modified = json.loads(json.dumps(manifest))
                    if field == "version":
                        modified[field] = "sha256:" + "0" * 64
                    else:
                        modified[field]["capability_manifest_digest"] = "sha256:" + "0" * 64
                    path.write_text(json.dumps(modified))
                    with self.assertRaisesRegex(ReleaseCorrupt, "versions differ"):
                        ReleaseCatalog(out).resolve("codex").artifact_bytes()

    def test_new_capability_source_changes_package_identity_and_freshness(self):
        with tempfile.TemporaryDirectory(prefix="oc-bootstrap-source-") as directory:
            out = Path(directory) / "releases"
            original = ROOT / ".gen" / "oc-app-capability-manifest.v2.json"
            before = build("codex", out, original)
            source = json.loads(original.read_text())
            source["source_revision"] = "sha256:" + "1" * 64
            source["content_digest"] = _digest({
                key: value for key, value in source.items() if key != "content_digest"})
            changed = Path(directory) / "source.json"
            changed.write_text(json.dumps(source))
            self.assertFalse(check(["codex"], out, changed, profile="runtime"))
            after = build("codex", out, changed)
            self.assertNotEqual(before["version"], after["version"])
            self.assertNotEqual(before["tar_digest"], after["tar_digest"])
            self.assertEqual(after["bootstrap_source"]["capability_manifest_digest"],
                             source["content_digest"])
            ReleaseCatalog(out).resolve("codex").artifact_bytes()

    def test_wrong_profile_is_rejected_and_legacy_component_artifacts_remain_readable(self):
        with tempfile.TemporaryDirectory(prefix="oc-bootstrap-legacy-") as directory:
            out = Path(directory)
            manifest = build("codex", out, ROOT / ".gen" / "oc-app-capability-manifest.v2.json")
            manifest["bootstrap_source"]["profile"] = "architecture"
            (out / "codex.manifest.json").write_text(json.dumps(manifest))
            with self.assertRaises(ReleaseCorrupt):
                ReleaseCatalog(out).resolve("codex")
            body = b"legacy opaque component"
            artifact = out / "client.tar.gz"
            artifact.write_bytes(body)
            from distribution.package.managed_unit_release import digest
            (out / "client.manifest.json").write_text(json.dumps({
                "schema": "oc.component-release/1", "component": "client",
                "version": digest(body), "tar": artifact.name, "tar_digest": digest(body),
            }))
            self.assertEqual(ReleaseCatalog(out).resolve("client").artifact_bytes(), body)
