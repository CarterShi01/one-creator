"""Offline gates for the native OC Autopilot official-site publication."""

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
from deployment.official.autopilot_bundle import (
    AutopilotBundleError,
    artifact_name,
    inspect_archive,
    stage_product,
    write_launchers,
)
from deployment.official.autopilot_release import AutopilotReleaseError, seal, verify


class AutopilotReleaseTest(unittest.TestCase):
    revision = "c" * 40
    version = "0.1.0"
    engine = {"commit": "a" * 40, "version": "0.14.0", "patches": ["slim.patch"]}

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
            "oc_autopilot/cli.py": {"sha256": "1" * 64, "tier": "native"},
            "omnigent/onboarding/secrets.py": {"sha256": "2" * 64, "tier": "native"},
            "omnigent/runtime/compaction.py": {"sha256": "3" * 64, "tier": "native"},
            "omnigent/server/server_config.py": {"sha256": "4" * 64, "tier": "native"},
            "omnigent/server/schemas.py": {"sha256": "5" * 64, "tier": "interpreted"},
        }
        coverage = {"native_modules": 4, "interpreted_modules": 1, "native_lines": 900,
                    "interpreted_lines": 100, "interpreted_line_share": 0.1}
        receipt = {
            "schema": PROTECTION_SCHEMA,
            "platform": platform,
            "toolchain": {"cython": "3", "zig": "0", "lock_sha256": "6" * 64,
                          "python_archive_sha256": "7" * 64},
            "library": {"file": "_oc_native.so", "sha256": digest, "bytes": len(library)},
            "coverage": coverage,
            "build": {"translated": 4, "compiled": 4, "reused": 0, "jobs": 1, "seconds": 1},
            "modules": modules,
        }
        runtime = {
            "schema": "oc.autopilot-native-bundle/1", "version": self.version,
            "source_revision": self.revision, "platform": platform,
            "built_at": "2026-11-10T00:00:00Z",
            "python": {"version": "3.12", "archive_sha256": "7" * 64},
            "dependency_lock_sha256": "8" * 64, "engine": self.engine,
            "product_inputs": {"internal.whl": "9" * 64},
            "protection": {"schema": PROTECTION_SCHEMA, "library": receipt["library"],
                           "coverage": coverage, "toolchain": receipt["toolchain"],
                           "verified": {"loaded": 4, "native": 4}},
        }
        path = self.publication / artifact_name(self.version, platform)
        with tarfile.open(path, "w:xz") as archive:
            self._add(archive, "product/_oc_native.so", library, 0o755)
            self._add(archive, "product/product-protection.json", json.dumps(receipt).encode())
            self._add(archive, "runtime.json", json.dumps(runtime).encode())
            if source:
                self._add(archive, "product/oc_autopilot/secret.py", b"print('leak')\n")
            if wheel:
                self._add(archive, "internal/product.whl", b"wheel")
        return path

    def _artifacts(self) -> None:
        for platform in ("linux-x86_64", "linux-arm64"):
            self._archive(platform)

    def test_seal_binds_native_platforms_installer_and_source_revision(self):
        value = seal(self.publication, self.revision, self.key_path, public_key_b64=self.public,
                     created_at="2026-11-10T00:00:00Z")
        self.assertEqual(value["source_revision"], self.revision)
        self.assertEqual(set(value["artifacts"]), {"linux-x86_64", "linux-arm64"})
        self.assertTrue(all(row["protection"]["proprietary_native"]
                            for row in value["artifacts"].values()))
        installer = (self.publication / "install.sh").read_text()
        self.assertIn("python/bin/python3", installer)
        self.assertIn("pkeyutl -verify", installer)
        self.assertIn("systemctl --user is-active --quiet oc-autopilot.service", installer)
        self.assertIn('"$bin/oc-autopilot" service install', installer)
        self.assertNotIn("python3.12", installer)
        self.assertEqual(verify(self.publication, public_key_b64=self.public), value)
        with (self.publication / value["artifacts"]["linux-x86_64"]["file"]).open("ab") as stream:
            stream.write(b"changed")
        with self.assertRaisesRegex(AutopilotReleaseError, "artifact bytes differ"):
            verify(self.publication, public_key_b64=self.public)

    def test_wrong_signer_extra_file_and_changed_installer_fail_closed(self):
        other = Ed25519PrivateKey.generate()
        other_path = self.root / "other.pem"
        other_path.write_bytes(other.private_bytes(serialization.Encoding.PEM,
                                                   serialization.PrivateFormat.PKCS8,
                                                   serialization.NoEncryption()))
        os.chmod(other_path, 0o600)
        with self.assertRaisesRegex(AutopilotReleaseError, "pinned"):
            seal(self.publication, self.revision, other_path, public_key_b64=self.public)
        seal(self.publication, self.revision, self.key_path, public_key_b64=self.public)
        (self.publication / "source.whl").write_bytes(b"source")
        with self.assertRaisesRegex(AutopilotReleaseError, "inventory"):
            verify(self.publication, public_key_b64=self.public)
        (self.publication / "source.whl").unlink()
        (self.publication / "install.sh").write_text("changed")
        with self.assertRaisesRegex(AutopilotReleaseError, "derived"):
            verify(self.publication, public_key_b64=self.public)

    def test_source_and_internal_wheel_are_rejected_inside_artifact(self):
        source = self._archive("linux-x86_64", source=True)
        with self.assertRaisesRegex(AutopilotBundleError, "product source"):
            inspect_archive(source)
        wheel = self._archive("linux-x86_64", wheel=True)
        with self.assertRaisesRegex(AutopilotBundleError, "wheel embedded"):
            inspect_archive(wheel)

    def test_release_cli_imports_from_outside_the_repository(self):
        script = Path(__file__).resolve().parents[1] / "official/autopilot_release.py"
        result = subprocess.run(
            [sys.executable, str(script), "--help"], cwd=self.root,
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("native OC Autopilot", result.stdout)


class AutopilotBundleStageTest(unittest.TestCase):
    def test_stable_command_symlink_resolves_the_runtime(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            runtime = root / "runtime"
            python = runtime / "python/bin/python3"
            python.parent.mkdir(parents=True)
            python.write_text("#!/bin/sh\nprintf '%s\\n' \"$PYTHONPATH|$*\"\n")
            os.chmod(python, 0o755)
            write_launchers(runtime)
            stable = root / "bin/oc-autopilot"
            stable.parent.mkdir()
            stable.symlink_to(runtime / "bin/oc-autopilot")
            result = subprocess.run([str(stable), "--version"], capture_output=True,
                                    text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(
                result.stdout.strip(),
                f"{runtime}/product:{runtime}/envs/core|-s -m oc_autopilot --version",
            )

    def test_internal_wheels_are_inputs_not_customer_artifacts(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            wheel = root / "internal.whl"
            with zipfile.ZipFile(wheel, "w") as archive:
                archive.writestr("oc_autopilot/__init__.py", "VALUE = 1\n")
                archive.writestr("oc_autopilot/api.pyi", "VALUE: int\n")
                archive.writestr("oc_autopilot/py.typed", "")
                archive.writestr("omnigent/db/alembic.ini", "[alembic]\nscript_location = x\n")
                archive.writestr("omnigent/db/migrations/versions/2bad_name.py", "revision='x'\n")
                archive.writestr("omnigent/db/migrations/script.py.mako", "from alembic import op\n")
                archive.writestr("internal-1.dist-info/METADATA", "Name: internal\n")
            product = root / "product"
            receipt = stage_product([wheel], product)
            self.assertEqual(set(receipt), {"internal.whl"})
            self.assertTrue((product / "oc_autopilot/__init__.py").is_file())
            self.assertFalse((product / "oc_autopilot/api.pyi").exists())
            self.assertFalse((product / "oc_autopilot/py.typed").exists())
            self.assertTrue((product / "omnigent/db/migrations/versions/m_2bad_name.py").is_file())
            self.assertFalse((product / "omnigent/db/migrations/script.py.mako").exists())
            self.assertIn("sourceless = true", (product / "omnigent/db/alembic.ini").read_text())

    def test_internal_wheel_traversal_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            wheel = root / "bad.whl"
            with zipfile.ZipFile(wheel, "w") as archive:
                archive.writestr("../escape.py", "bad = True\n")
            with self.assertRaisesRegex(AutopilotBundleError, "unsafe internal wheel"):
                stage_product([wheel], root / "product")


if __name__ == "__main__":
    unittest.main()
