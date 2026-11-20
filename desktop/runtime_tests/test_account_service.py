import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from desktop import runtime


def _bundle(origin):
    from deployment.native.bundle import RuntimeBundle
    return RuntimeBundle(release_id="1.2.3-abcdefabcdef", official_home=origin,
                         python=Path("/python"), core_paths=(), web_root=None, packaged=True)


class AccountServiceTests(unittest.TestCase):
    def test_bundled_public_origin_is_returned_without_reading_workload_credentials(self):
        with mock.patch("deployment.native.bundle.resolve_bundle", return_value=_bundle("https://home.example")):
            self.assertEqual(runtime.Effects().account_service(None),
                             {"available": True, "officialOrigin": "https://home.example"})

    def test_missing_bundle_is_an_explicit_unavailable_capability(self):
        from deployment.native.bundle import BundleError
        with mock.patch("deployment.native.bundle.resolve_bundle", side_effect=BundleError("x")):
            result = runtime.Effects().account_service(None)
        self.assertFalse(result["available"])

    def test_installed_placement_origin_never_exposes_configuration_secrets(self):
        import base64
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from deployment.native import state
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory).resolve(strict=True)
            base.chmod(0o700)
            root = base / "OC" / "instance"
            key = base64.b64encode(Ed25519PrivateKey.generate().public_key().public_bytes(
                serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)).decode()
            state.initialize(root, release_id="1.2.3-abcdefabcdef",
                             official_home="https://account.example", handoff_public_key_b64=key)
            result = runtime.Effects().account_service(root)
            self.assertEqual(result, {"available": True, "officialOrigin": "https://account.example"})
            self.assertNotIn("SECRET", json.dumps(result))

    def test_nonpublic_or_credential_bearing_account_service_fails_closed(self):
        for origin in ["http://127.0.0.1:42", "http://home.example", "https://u:p@home.example", "https://home.example/account"]:
            with self.subTest(origin=origin):
                with mock.patch("deployment.native.bundle.resolve_bundle", return_value=_bundle(origin)):
                    with self.assertRaises(runtime.FacadeError):
                        runtime.Effects().account_service(None)

    def test_owner_continuation_accepts_canonical_and_legacy_fragment_without_query(self):
        for path in ["/account", "/console"]:
            url = f"https://home.example{path}#claim=2222-3333"
            with mock.patch("deployment.first_boot.first_boot_complete", return_value=False), \
                    mock.patch("deployment.pairing.pairing_review", return_value={"claim_url": url}):
                self.assertEqual(runtime.Effects().owner_continuation(Path("/unused"), "https://oc.example")["verificationUrl"], url)
        # The public security code is passed on only in its exact shape.
        for code, expected in [("0123456789abcdef", "0123456789abcdef"), ("<b>", None), (None, None)]:
            with mock.patch("deployment.first_boot.first_boot_complete", return_value=False), \
                    mock.patch("deployment.pairing.pairing_review", return_value={"claim_url": url, "security_code": code}):
                self.assertEqual(runtime.Effects().owner_continuation(Path("/unused"), "https://oc.example")["securityCode"], expected)
        for suffix in ["/account?claim=2222-3333", "/account#claim=invalid", "/other#claim=2222-3333"]:
            with mock.patch("deployment.first_boot.first_boot_complete", return_value=False), \
                    mock.patch("deployment.pairing.pairing_review", return_value={"claim_url": "https://home.example" + suffix}):
                with self.assertRaises(runtime.FacadeError):
                    runtime.Effects().owner_continuation(Path("/unused"), "https://oc.example")
