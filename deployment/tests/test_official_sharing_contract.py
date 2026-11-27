from pathlib import Path
import re
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[2]


class OfficialSharingDeploymentTests(unittest.TestCase):
    def test_existing_official_process_opts_in_without_an_extra_public_port(self):
        source = (ROOT / r"deployment/official/official-home.compose.yaml").read_text(encoding="utf-8")
        service = yaml.safe_load(source)["services"]["official-home"]
        env = service["environment"]
        self.assertEqual(env["OC_SHARING_ENABLED"], "${OC_SHARING_ENABLED:-0}")
        self.assertEqual(env["OC_SHARING_STATE_DIR"], env["OC_HOME_STATE_DIR"] + "/sharing")
        self.assertEqual(env["OC_SHARING_MASTER_KEY_B64"], "${OC_SHARING_MASTER_KEY_B64:-}")
        self.assertEqual(env["OC_SHARING_STORAGE_MAX_BYTES"], "${OC_SHARING_STORAGE_MAX_BYTES:-10737418240}")
        self.assertEqual(env["OC_SHARING_SENDER_MAX_BYTES"], "${OC_SHARING_SENDER_MAX_BYTES:-536870912}")
        self.assertEqual(env["OC_SHARING_SENDER_MAX_ITEMS"], "${OC_SHARING_SENDER_MAX_ITEMS:-1000}")
        self.assertEqual(service["network_mode"], "host")
        self.assertNotIn("ports", service)
        self.assertEqual(env["OC_PANEL_HOST"], "127.0.0.1")

    def test_signed_namespace_is_not_gated_by_a_browser_cookie_or_rewritten(self):
        source = (ROOT / r"official/site/operations/oc-cockpit-next-app.conf").read_text(encoding="utf-8")
        match = re.search(
            r"location \^~ /api/sharing/ \{(.*?)\n\}", source, re.S,
        )
        self.assertIsNotNone(match)
        block = match.group(1)
        for expected in (
            "auth_request off;", "client_max_body_size 12m;",
            "proxy_pass http://127.0.0.1:18787;", "proxy_http_version 1.1;",
            "proxy_request_buffering off;", "proxy_buffering off;",
            "proxy_max_temp_file_size 0;", "limit_except GET POST { deny all; }",
        ):
            self.assertIn(expected, block)
        self.assertNotIn("rewrite ", block)
        self.assertNotIn("Access-Control-Allow-Origin", block)
        self.assertNotIn("X-OC-Signature", block)

    def test_static_staging_does_not_accidentally_reach_the_production_mailbox(self):
        source = (ROOT / r"official/site/operations/contextoctopus.staging.nginx.conf").read_text(encoding="utf-8")
        self.assertNotIn("18787", source)
        self.assertNotIn("proxy_pass", source)
        self.assertIn("location / {", source)


if __name__ == "__main__":
    unittest.main()
