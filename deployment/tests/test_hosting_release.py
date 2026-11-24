"""Offline gates for the native hosting component and its official-site publication."""

from __future__ import annotations

import base64
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest
import zipfile

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from deployment.native.protect import SCHEMA as PROTECTION_SCHEMA
from deployment.official.hosting_bundle import (
    HostingBundleError,
    SUPPORTED_PLATFORMS,
    artifact_name,
    inspect_archive,
    stage_adapters,
    stage_product,
    write_launchers,
)
from deployment.official.hosting_release import HostingReleaseError, seal, verify
from hosting.packaging.fetch_adapters import _remove_dangling_symlinks, _remove_path


class HostingReleaseTest(unittest.TestCase):
    revision = "c" * 40
    version = "0.2.0"
    adapters = {"claude-agent-acp": "1.0.0", "codex-acp": "1.0.0"}

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.publication = self.root / "publication"
        self.publication.mkdir()
        self.key = Ed25519PrivateKey.generate()
        self.key_path = self.root / "key.pem"
        self.key_path.write_bytes(self.key.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption()))
        os.chmod(self.key_path, 0o600)
        self.public = base64.b64encode(self.key.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()
        self._artifacts()

    def tearDown(self):
        self.temporary.cleanup()

    @staticmethod
    def _add(archive: tarfile.TarFile, name: str, content: bytes, mode: int = 0o644) -> None:
        info = tarfile.TarInfo(name)
        info.size = len(content)
        info.mode = mode
        archive.addfile(info, io.BytesIO(content))

    def _archive(self, platform: str, *, source: bool = False, wheel: bool = False) -> Path:
        library = ("native-" + platform).encode()
        import hashlib
        digest = hashlib.sha256(library).hexdigest()
        modules = {
            "oc_hosting/cli.py": {"sha256": "1" * 64, "tier": "native"},
            "oc_hosting/engine/acp.py": {"sha256": "2" * 64, "tier": "native"},
        }
        coverage = {"native_modules": 2, "interpreted_modules": 0, "native_lines": 900,
                    "interpreted_lines": 0, "interpreted_line_share": 0.0}
        library_file = "_oc_native.pyd" if platform.startswith("windows-") else "_oc_native.so"
        receipt = {
            "schema": PROTECTION_SCHEMA,
            "platform": platform,
            "toolchain": {"cython": "3", "zig": "0", "lock_sha256": "6" * 64,
                          "python_archive_sha256": "7" * 64},
            "library": {"file": library_file, "sha256": digest, "bytes": len(library)},
            "coverage": coverage,
            "build": {"translated": 4, "compiled": 4, "reused": 0, "jobs": 1, "seconds": 1},
            "modules": modules,
        }
        runtime = {
            "schema": "oc.hosting-native-bundle/1", "version": self.version,
            "source_revision": self.revision, "platform": platform,
            "built_at": "2026-11-10T00:00:00Z",
            "python": {"version": "3.12", "archive_sha256": "7" * 64},
            "adapters": self.adapters,
            "product_inputs": {"internal.whl": "9" * 64},
            "protection": {"schema": PROTECTION_SCHEMA, "library": receipt["library"],
                           "coverage": coverage, "toolchain": receipt["toolchain"],
                           "verified": {"loaded": 4, "native": 4}},
        }
        path = self.publication / artifact_name(self.version, platform)
        with tarfile.open(path, "w:xz") as archive:
            self._add(archive, "product/" + library_file, library, 0o755)
            self._add(archive, "product/product-protection.json", json.dumps(receipt).encode())
            self._add(archive, "runtime.json", json.dumps(runtime).encode())
            if source:
                self._add(archive, "product/oc_hosting/secret.py", b"print('leak')\n")
            if wheel:
                self._add(archive, "internal/product.whl", b"wheel")
        return path

    def _artifacts(self) -> None:
        for platform in SUPPORTED_PLATFORMS:
            self._archive(platform)

    def test_seal_binds_native_platforms_installer_and_source_revision(self):
        value = seal(self.publication, self.revision, self.key_path, public_key_b64=self.public,
                     created_at="2026-11-10T00:00:00Z")
        self.assertEqual(value["source_revision"], self.revision)
        self.assertEqual(set(value["artifacts"]),
                         {"windows-x86_64", "macos-arm64", "linux-x86_64", "linux-arm64"})
        self.assertEqual(value["adapters"], self.adapters)
        self.assertTrue(all(row["protection"]["proprietary_native"]
                            for row in value["artifacts"].values()))
        installer = (self.publication / "install.sh").read_text()
        self.assertIn("python/bin/python3", installer)
        self.assertIn("pkeyutl -verify", installer)
        self.assertIn("systemctl --user is-active --quiet oc-hosting.service", installer)
        self.assertIn('"$bin/oc-hosting" service install', installer)
        self.assertIn("https://oc.enjoyapier.cloud/hosting", installer)
        self.assertNotIn("windows-x86_64", installer)
        self.assertNotIn("python3.12", installer)
        self.assertEqual(verify(self.publication, public_key_b64=self.public), value)
        with (self.publication / value["artifacts"]["linux-x86_64"]["file"]).open("ab") as stream:
            stream.write(b"changed")
        with self.assertRaisesRegex(HostingReleaseError, "artifact bytes differ"):
            verify(self.publication, public_key_b64=self.public)

    def test_wrong_signer_extra_file_and_changed_installer_fail_closed(self):
        other = Ed25519PrivateKey.generate()
        other_path = self.root / "other.pem"
        other_path.write_bytes(other.private_bytes(serialization.Encoding.PEM,
                                                   serialization.PrivateFormat.PKCS8,
                                                   serialization.NoEncryption()))
        os.chmod(other_path, 0o600)
        with self.assertRaisesRegex(HostingReleaseError, "pinned"):
            seal(self.publication, self.revision, other_path, public_key_b64=self.public)
        seal(self.publication, self.revision, self.key_path, public_key_b64=self.public)
        (self.publication / "source.whl").write_bytes(b"source")
        with self.assertRaisesRegex(HostingReleaseError, "inventory"):
            verify(self.publication, public_key_b64=self.public)
        (self.publication / "source.whl").unlink()
        (self.publication / "install.sh").write_text("changed")
        with self.assertRaisesRegex(HostingReleaseError, "derived"):
            verify(self.publication, public_key_b64=self.public)

    def test_source_and_internal_wheel_are_rejected_inside_artifact(self):
        source = self._archive("linux-x86_64", source=True)
        with self.assertRaisesRegex(HostingBundleError, "product source"):
            inspect_archive(source)
        wheel = self._archive("linux-x86_64", wheel=True)
        with self.assertRaisesRegex(HostingBundleError, "wheel embedded"):
            inspect_archive(wheel)

    def test_release_cli_imports_from_outside_the_repository(self):
        script = Path(__file__).resolve().parents[1] / "official/hosting_release.py"
        result = subprocess.run(
            [sys.executable, str(script), "--help"], cwd=self.root,
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("native hosting component", result.stdout)

    def test_a_missing_platform_or_different_adapters_fail_closed(self):
        (self.publication / artifact_name(self.version, "macos-arm64")).unlink()
        with self.assertRaisesRegex(HostingReleaseError, "macos-arm64"):
            seal(self.publication, self.revision, self.key_path, public_key_b64=self.public)
        self.adapters = {"claude-agent-acp": "1.0.1", "codex-acp": "1.0.0"}
        self._archive("macos-arm64")
        with self.assertRaisesRegex(HostingReleaseError, "different adapters"):
            seal(self.publication, self.revision, self.key_path, public_key_b64=self.public)


class HostingBundleStageTest(unittest.TestCase):
    def test_stable_command_symlink_resolves_the_runtime(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            runtime = root / "runtime"
            python = runtime / "python/bin/python3"
            python.parent.mkdir(parents=True)
            python.write_text("#!/bin/sh\nprintf '%s\\n' \"$PYTHONPATH|$*\"\n")
            os.chmod(python, 0o755)
            write_launchers(runtime, "linux-x86_64")
            stable = root / "bin/oc-hosting"
            stable.parent.mkdir()
            stable.symlink_to(runtime / "bin/oc-hosting")
            result = subprocess.run([str(stable), "--version"], capture_output=True,
                                    text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(
                result.stdout.strip(),
                f"{runtime}/product|-s -m oc_hosting --version",
            )
            windows = root / "windows"
            write_launchers(windows, "windows-x86_64")
            self.assertFalse((windows / "bin").exists())

    def test_internal_wheels_are_inputs_not_customer_artifacts(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            wheel = root / "internal.whl"
            with zipfile.ZipFile(wheel, "w") as archive:
                archive.writestr("oc_hosting/__init__.py", "VALUE = 1\n")
                archive.writestr("oc_hosting/api.pyi", "VALUE: int\n")
                archive.writestr("oc_hosting/py.typed", "")
                archive.writestr("oc_hosting/catalog.json", "{}")
                archive.writestr("internal-1.dist-info/METADATA", "Name: internal\n")
            product = root / "product"
            receipt = stage_product([wheel], product)
            self.assertEqual(set(receipt), {"internal.whl"})
            self.assertTrue((product / "oc_hosting/__init__.py").is_file())
            self.assertTrue((product / "oc_hosting/catalog.json").is_file())
            self.assertFalse((product / "oc_hosting/api.pyi").exists())
            self.assertFalse((product / "oc_hosting/py.typed").exists())

    def test_internal_wheel_traversal_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            wheel = root / "bad.whl"
            with zipfile.ZipFile(wheel, "w") as archive:
                archive.writestr("../escape.py", "bad = True\n")
            with self.assertRaisesRegex(HostingBundleError, "unsafe internal wheel"):
                stage_product([wheel], root / "product")


class AdapterStageTest(unittest.TestCase):
    def test_adapter_pruning_removes_files_directories_and_dangling_npm_links(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            dependency = root / "node_modules/@openai"
            dependency.mkdir(parents=True)
            (dependency / "payload").write_text("agent", encoding="utf-8")
            bin_dir = root / "node_modules/.bin"
            bin_dir.mkdir(parents=True)
            link = bin_dir / "codex"
            link.symlink_to("../@openai/codex/bin/codex.js")
            regular = root / "remove-me"
            regular.write_text("temporary", encoding="utf-8")

            _remove_path(dependency)
            _remove_path(regular)
            _remove_dangling_symlinks(root)

            self.assertFalse(dependency.exists())
            self.assertFalse(regular.exists())
            self.assertFalse(link.is_symlink())

    def _fetched(self, root: Path, versions: dict[str, str]) -> Path:
        source = root / "fetched"
        for name, version in versions.items():
            folder = source / name / "dist"
            folder.mkdir(parents=True)
            (folder / "index.js").write_text("", encoding="utf-8")
            (source / name / "adapter.json").write_text(json.dumps({
                "schema": "oc.hosting-adapter/1", "name": name, "version": version,
                "entry": "dist/index.js"}), encoding="utf-8")
        return source

    def test_pinned_prefetched_adapters_are_copied_and_unpinned_ones_refused(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = self._fetched(root, {"claude-agent-acp": "1.0.0", "codex-acp": "2.0.0"})
            pins = {"claude-agent-acp": {"name": "claude-agent-acp", "version": "1.0.0"},
                    "codex-acp": {"name": "codex-acp", "version": "2.0.0"}}
            from unittest.mock import patch
            with patch("deployment.official.hosting_bundle.adapter_pins", return_value=pins):
                versions = stage_adapters(source, root / "out")
                self.assertEqual(versions, {"claude-agent-acp": "1.0.0", "codex-acp": "2.0.0"})
                self.assertTrue((root / "out" / "codex-acp" / "dist" / "index.js").is_file())
                pins["codex-acp"]["version"] = "2.0.1"
                with self.assertRaisesRegex(HostingBundleError, "pinned version"):
                    stage_adapters(source, root / "again")
                pins["codex-acp"]["version"] = ""
                with self.assertRaisesRegex(HostingBundleError, "no pinned version"):
                    stage_adapters(source, root / "third")
            # The repository's pins name exactly the adapters of the Agent directory.
            with self.assertRaisesRegex(HostingBundleError, "missing"):
                stage_adapters(root / "nothing", root / "fourth")


if __name__ == "__main__":
    unittest.main()
