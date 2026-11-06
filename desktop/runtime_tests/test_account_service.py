import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from desktop import runtime


class AccountServiceTests(unittest.TestCase):
    def test_only_approved_public_origin_is_returned_without_reading_workload_credentials(self):
        effects = runtime.Effects()
        with mock.patch.object(effects, "_release_inputs", return_value={"officialHome": "https://home.example"}):
            self.assertEqual(effects.account_service(None), {"available": True, "officialOrigin": "https://home.example"})

    def test_missing_metadata_is_an_explicit_unavailable_capability(self):
        with mock.patch.object(runtime.Effects, "_release_inputs", return_value={}):
            result = runtime.Effects().account_service(None)
        self.assertFalse(result["available"])
        self.assertIn("no approved", result["reason"])

    def test_local_public_account_origin_never_exposes_configuration_secrets(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve(strict=True)
            runtime._write_json(root / "config" / "instance.json", {
                "environment": {"OC_OFFICIAL_HOME_ORIGIN": "https://account.example", "SECRET_KEY": "not-for-ui"},
                "api_key": "also-private",
            })
            with mock.patch.object(runtime.Effects, "_release_inputs", return_value={}):
                result = runtime.Effects().account_service(root)
            self.assertEqual(result, {"available": True, "officialOrigin": "https://account.example"})
            self.assertNotIn("private", json.dumps(result))

    def test_nonpublic_or_credential_bearing_account_service_fails_closed(self):
        for origin in ["http://127.0.0.1:42", "http://home.example", "https://u:p@home.example", "https://home.example/account"]:
            with self.subTest(origin=origin):
                with mock.patch.object(runtime.Effects, "_release_inputs", return_value={"officialHome": origin}):
                    with self.assertRaises(runtime.FacadeError):
                        runtime.Effects().account_service(None)

    @unittest.skipIf(runtime.sys.platform == "win32", "Windows first-owner continuation is owned by the WSL bridge")
    def test_owner_continuation_accepts_canonical_and_legacy_fragment_without_query(self):
        for path in ["/account", "/console"]:
            url = f"https://home.example{path}#claim=2222-3333"
            with mock.patch("deployment.first_boot.first_boot_plan", return_value={"claim_url": url}):
                self.assertEqual(runtime.Effects().owner_continuation(Path("/unused"), "https://oc.example")["verificationUrl"], url)
        for suffix in ["/account?claim=2222-3333", "/account#claim=invalid", "/other#claim=2222-3333"]:
            with mock.patch("deployment.first_boot.first_boot_plan", return_value={"claim_url": "https://home.example" + suffix}):
                with self.assertRaises(runtime.FacadeError):
                    runtime.Effects().owner_continuation(Path("/unused"), "https://oc.example")
