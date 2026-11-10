"""Offline gates for the signed OC Autopilot official-site publication."""

from __future__ import annotations

import base64
import io
import json
import os
from pathlib import Path
import tarfile
import tempfile
import unittest

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from deployment.official.autopilot_release import AutopilotReleaseError, seal, verify


class AutopilotReleaseTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.key = Ed25519PrivateKey.generate()
        self.key_path = self.root / "key.pem"
        self.key_path.write_bytes(self.key.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption()))
        os.chmod(self.key_path, 0o600)
        self.public = base64.b64encode(self.key.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()
        (self.root / "LATEST").write_text("0.1.0\n")
        (self.root / "install.sh").write_text("#!/bin/sh\nexit 0\n")
        inner = {"schema": "oc.autopilot-release/1", "version": "0.1.0",
                 "omnigent": {"commit": "a" * 40, "version": "0.14.0", "patches": ["slim.patch"]},
                 "wheels": {"oc_autopilot.whl": "b" * 64}}
        archive = self.root / "oc-autopilot-0.1.0.tar.gz"
        with tarfile.open(archive, "w:gz") as bundle:
            raw = (json.dumps(inner) + "\n").encode()
            info = tarfile.TarInfo("oc-autopilot-0.1.0/release.json")
            info.size = len(raw)
            bundle.addfile(info, io.BytesIO(raw))

    def tearDown(self):
        self.temporary.cleanup()

    def test_seal_binds_source_installer_engine_and_archive(self):
        value = seal(self.root, "c" * 40, self.key_path, public_key_b64=self.public,
                     created_at="2026-11-10T00:00:00Z")
        self.assertEqual(value["source_revision"], "c" * 40)
        self.assertEqual(value["engine"]["commit"], "a" * 40)
        self.assertEqual(verify(self.root, public_key_b64=self.public), value)
        with (self.root / value["archive"]["file"]).open("ab") as stream:
            stream.write(b"changed")
        with self.assertRaisesRegex(AutopilotReleaseError, "signed manifest"):
            verify(self.root, public_key_b64=self.public)

    def test_wrong_signer_and_unsafe_archive_fail_closed(self):
        other = Ed25519PrivateKey.generate()
        other_path = self.root / "other.pem"
        other_path.write_bytes(other.private_bytes(serialization.Encoding.PEM,
                                                   serialization.PrivateFormat.PKCS8,
                                                   serialization.NoEncryption()))
        os.chmod(other_path, 0o600)
        with self.assertRaisesRegex(AutopilotReleaseError, "pinned"):
            seal(self.root, "c" * 40, other_path, public_key_b64=self.public)
        archive = self.root / "oc-autopilot-0.1.0.tar.gz"
        with tarfile.open(archive, "w:gz") as bundle:
            info = tarfile.TarInfo("../escape")
            info.size = 1
            bundle.addfile(info, io.BytesIO(b"x"))
        with self.assertRaisesRegex(AutopilotReleaseError, "inventory"):
            seal(self.root, "c" * 40, self.key_path, public_key_b64=self.public)


if __name__ == "__main__":
    unittest.main()
