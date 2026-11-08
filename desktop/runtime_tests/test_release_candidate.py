from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from deployment.signature import RELEASE_KEY_ID, SIGNATURE_ALGORITHM, SIGNATURE_AUTHORITY
from desktop.verify_personal_release import verify_release_inputs


class ReleaseCandidateTests(unittest.TestCase):
    def fixture(self) -> tuple[tempfile.TemporaryDirectory[str], Path]:
        temporary = tempfile.TemporaryDirectory(prefix="oc-release-input-test-")
        root = Path(temporary.name)
        (root / "personal-release.json").write_text(json.dumps({
            "releaseUrl": (
                "https://releases.contextoctopus.com/releases/personal/1.2.3/"
                "contextoctopus-personal-1.2.3.tar.gz"
            ),
            "installerVersion": "1.2.3",
        }), encoding="utf-8")
        return temporary, root

    def test_exact_signed_personal_release_is_retained_as_evidence(self) -> None:
        temporary, root = self.fixture()
        self.addCleanup(temporary.cleanup)
        observed: dict[str, object] = {}

        def acquire(url: str, destination: Path, **options: object):
            observed.update(url=url, destination=destination, **options)
            release = SimpleNamespace(
                version="1.2.3",
                release_id="1.2.3-abcdef",
                manifest_sha256="sha256:" + "a" * 64,
            )
            signature = {
                "verified": True,
                "authority": SIGNATURE_AUTHORITY,
                "algorithm": SIGNATURE_ALGORITHM,
                "key_id": RELEASE_KEY_ID,
            }
            return release, signature

        receipt = verify_release_inputs(root, acquire=acquire)
        self.assertEqual(receipt["version"], "1.2.3")
        self.assertTrue(observed["apply"])
        evidence = json.loads(
            (root / "personal-release-verification.json").read_text(encoding="utf-8")
        )
        self.assertEqual(evidence["release_id"], "1.2.3-abcdef")

    def test_signature_and_version_mismatch_fail_closed(self) -> None:
        for version, verified, pattern in [("1.2.3", False, "signature"), ("1.2.4", True, "version")]:
            with self.subTest(version=version, verified=verified):
                temporary, root = self.fixture()
                self.addCleanup(temporary.cleanup)

                def acquire(*_args: object, **_options: object):
                    release = SimpleNamespace(
                        version=version,
                        release_id="fixture",
                        manifest_sha256="sha256:" + "a" * 64,
                    )
                    signature = {
                        "verified": verified,
                        "authority": SIGNATURE_AUTHORITY,
                        "algorithm": SIGNATURE_ALGORITHM,
                        "key_id": RELEASE_KEY_ID,
                    }
                    return release, signature

                with self.assertRaisesRegex(ValueError, pattern):
                    verify_release_inputs(root, acquire=acquire)
                self.assertFalse((root / "personal-release-verification.json").exists())


if __name__ == "__main__":
    unittest.main()
