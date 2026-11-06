"""Offline native/legacy contracts; never opens a real Home or starts a model."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
import unittest

import yaml
from native import registration

HERE = Path(__file__).resolve().parent


class NativeTests(unittest.TestCase):
    def test_public_registration(self):
        value = registration("https://example.invalid/mcp")
        self.assertEqual(value["headers"], {"Authorization": "Bearer ${OC_TOKEN}"})
        self.assertEqual(value["tools"], {"prompts": False, "resources": False})
        for endpoint in ("file:///tmp/config", "https://user:secret@example.invalid/mcp"):
            with self.assertRaises(ValueError): registration(endpoint)

    def test_explicit_native_cli_preserves_unrelated_home(self):
        with TemporaryDirectory() as folder:
            home = Path(folder)
            path = home / "config.yaml"
            path.write_text("provider: kept\nmcp_servers:\n  other:\n    url: https://other.invalid/mcp\n")
            before = path.read_bytes()
            command = [sys.executable, str(HERE / "native.py"), "--home", str(home),
                       "--endpoint", "https://example.invalid/mcp"]
            subprocess.run(command, check=True, capture_output=True)
            self.assertEqual(path.read_bytes(), before)
            subprocess.run([*command, "--yes"], check=True, capture_output=True)
            config = yaml.safe_load(path.read_text())
            self.assertEqual(config["provider"], "kept")
            self.assertEqual(set(config["mcp_servers"]), {"other", "oc-app"})
            subprocess.run([*command, "--yes"], check=True, capture_output=True)
            conflicting = [*command[:-1], "https://different.invalid/mcp", "--yes"]
            before = path.read_bytes()
            self.assertNotEqual(subprocess.run(conflicting, capture_output=True).returncode, 0)
            self.assertEqual(path.read_bytes(), before)

    def test_explicit_legacy_removal_keeps_data(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("legacy_remove", HERE.parent / "compat/distribution/uninstall.py")
        module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
        with TemporaryDirectory() as folder:
            home = Path(folder); path = home / "config.yaml"
            path.write_text("provider: kept\nmcp_servers:\n  owned: {url: old}\n  edited: {url: user}\n")
            (home / "sessions.db").write_bytes(b"private fixture")
            ledger = {"target": "hermes", "managed_config": {"mcp_servers": {
                "owned": {"url": "old"}, "edited": {"url": "original"}}}}
            before = path.read_bytes()
            self.assertEqual(module.remove(home, ledger)["matching_mcp_keys"], ["owned"])
            self.assertEqual(path.read_bytes(), before)
            module.remove(home, ledger, confirm=True)
            config = yaml.safe_load(path.read_text())
            self.assertEqual(config["mcp_servers"], {"edited": {"url": "user"}})
            self.assertEqual(config["provider"], "kept")
            self.assertEqual((home / "sessions.db").read_bytes(), b"private fixture")
            self.assertEqual((home / "config.yaml.before-legacy-uninstall").read_bytes(), before)

    def test_archived_releases_preserve_native_contract_and_home(self):
        for stem in ("hermes", "hermes-architecture"):
            archive = HERE / "releases" / (stem + ".tar.gz")
            manifest = json.loads(archive.with_name(stem + ".manifest.json").read_text())
            self.assertEqual(manifest["tar_digest"], "sha256:" + hashlib.sha256(archive.read_bytes()).hexdigest())
            with TemporaryDirectory() as folder:
                base = Path(folder); package = base / "package"; package.mkdir()
                with tarfile.open(archive) as bundle: bundle.extractall(package, filter="data")
                root = base / "home"; root.mkdir(); state = base / "state/user.json"
                (root / "config.yaml").write_text("provider: preserved\ncustom:\n  local: true\nmcp_servers:\n  stale: {}\n")
                (root / "local.txt").write_text("user-owned")
                command = [sys.executable, str(package / "apply.py"), "--root", str(root),
                           "--state", str(state), "--native-mode", "skip", "--adopt"]
                self.assertEqual(subprocess.check_output(command, text=True).strip(), "applied")
                self.assertEqual(subprocess.check_output(command, text=True).strip(), "noop")
                config = yaml.safe_load((root / "config.yaml").read_text())
                name = "oc-architecture" if stem.endswith("architecture") else "oc-app"
                self.assertEqual(set(config["mcp_servers"]), {name})
                self.assertEqual(config["mcp_servers"][name]["tools"], {"prompts": False, "resources": False})
                self.assertEqual(config["provider"], "preserved")
                self.assertTrue(config["custom"]["local"])
                self.assertEqual((root / "local.txt").read_text(), "user-owned")


if __name__ == "__main__": unittest.main()