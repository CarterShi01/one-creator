"""Hermes-only source and build checks; no Docker, model, OC or live data."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from hermes.build import source_manager as sources

ROOT = Path(__file__).resolve().parents[2]


class StandaloneSourceTests(unittest.TestCase):
    def test_relocated_imports_and_plan_deny_product_packages(self):
        with tempfile.TemporaryDirectory(prefix="hermes-only-") as raw:
            root = Path(raw)
            shutil.copytree(ROOT / "hermes", root / "hermes", ignore=shutil.ignore_patterns(
                "__pycache__", ".gen", "vendor", "node_modules", "ui", "client"))
            script = '''
import importlib, importlib.abc, json, sys, types
class Deny(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'oc_app','storage','ops','distribution','cockpit'}:
            raise AssertionError('forbidden import: ' + fullname)
sys.meta_path.insert(0, Deny())
# Only the separately installed upstream agent API is doubled. Never stub any
# denied OC package. Real locked upstream code is exercised by fresh-patches.
for name in ['gateway','gateway.config','gateway.platforms','gateway.platforms.api_server']:
    module = types.ModuleType(name)
    module.__path__ = []
    sys.modules[name] = module
sys.modules['gateway.config'].PlatformConfig = type('PlatformConfig', (), {})
sys.modules['gateway.platforms.api_server'].APIServerAdapter = type('APIServerAdapter', (), {})
for name in ['hermes.mock.operate','hermes.mock_runtime','hermes.mock_bootstrap',
    'hermes.mock_job','hermes.mock.facade','hermes.mock.preflight','hermes.mock.migrate',
    'hermes.resident_sender','hermes.native_reporting','hermes.conversation_reporting',
    'hermes.instances.cron.service','hermes.resource_agents.service']:
    importlib.import_module(name)
from hermes.mock_runtime import render, source_manifest, load_mock_locks
from pathlib import Path
assert len(render()['services']) == 13
locks = load_mock_locks()
assert all(p.is_relative_to(Path.cwd()/'hermes') for l in locks
           for p in (l.checkout,l.build_path,l.source_file,*l.patches))
assert not any(n.startswith('hermes.compat') for n in sys.modules)
print(json.dumps(source_manifest(), sort_keys=True))
'''
            import os
            env = dict(os.environ)
            env.pop("PYTHONPATH", None)
            result = subprocess.run([sys.executable, "-B", "-c", script], cwd=root,
                                    env=env, text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            manifest = json.loads(result.stdout)
            self.assertEqual({r["id"] for r in manifest}, {"hermes-agent", "hermes-webui"})

    def test_lock_paths_and_original_patch_identity(self):
        locks = sources.load_locks()
        for lock in locks:
            self.assertTrue(lock.checkout.is_relative_to(ROOT / "hermes"))
            self.assertTrue(lock.build_path.is_relative_to(ROOT / "hermes"))
            payload = {"id": lock.id, "repository": lock.repository,
                       "commit": lock.commit, "patches": [
                {"path": p.relative_to(ROOT).as_posix(),
                 "sha256": hashlib.sha256(p.read_bytes()).hexdigest()} for p in lock.patches]}
            expected = hashlib.sha256(json.dumps(payload, sort_keys=True,
                separators=(",", ":")).encode()).hexdigest()
            self.assertEqual(lock.materialization_key, expected)

    def test_reject_outside_paths(self):
        for path in ("ops/source.lock.yaml", "hermes/../outside", "/tmp/outside"):
            with self.assertRaises(sources.SourceError):
                sources._local((ROOT / "hermes").resolve(), path)

    def test_real_git_materialization_is_hermes_local_and_reusable(self):
        # A local fixture object graph, not a commit to the working repository.
        import os
        with tempfile.TemporaryDirectory(prefix="hermes-build-fixture-") as raw:
            root = Path(raw) / "hermes"
            checkout = root / "vendor/fixture"
            checkout.mkdir(parents=True)
            def git(*args, data=None):
                return subprocess.run(["git", "--no-pager", *args], cwd=checkout,
                    input=data, text=True, capture_output=True, check=True,
                    env=dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull,
                        GIT_AUTHOR_NAME="Fixture", GIT_AUTHOR_EMAIL="fixture@example.invalid",
                        GIT_COMMITTER_NAME="Fixture", GIT_COMMITTER_EMAIL="fixture@example.invalid")).stdout.strip()
            git("init", "-q")
            blob = git("hash-object", "-w", "--stdin", data="before\n")
            tree = git("mktree", data=f"100644 blob {blob}\tfixture.txt\n")
            commit = git("commit-tree", tree, data="local test object\n")
            git("checkout", "--detach", commit)
            git("remote", "add", "origin", "https://example.invalid/hermes.git")
            patch = root / "change.patch"
            patch.write_bytes(b"diff --git a/fixture.txt b/fixture.txt\r\n--- a/fixture.txt\r\n+++ b/fixture.txt\r\n@@ -1 +1 @@\r\n-before\r\n+after\r\n")
            lock = sources.SourceLock("fixture", "https://example.invalid/hermes.git",
                                      commit, checkout, (patch,), root / "lock.yaml", root)
            destination = sources.materialize(lock)
            self.assertTrue(destination.is_relative_to(root))
            self.assertEqual((destination / "fixture.txt").read_text(), "after\n")
            self.assertEqual((checkout / "fixture.txt").read_text(), "before\n")
            self.assertFalse((destination / ".git/objects/info/alternates").exists())
            self.assertEqual(sources.materialize(lock), destination)
            self.assertIn(b"\r\n", patch.read_bytes())
