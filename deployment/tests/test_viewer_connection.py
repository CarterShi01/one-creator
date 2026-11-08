import contextlib
import io
import json
import unittest
from pathlib import Path
from unittest.mock import patch

from deployment.handoff import HandoffError, validated_endpoint, viewer_connection
from deployment.status import STATUS_SCHEMA


class ViewerConnectionTests(unittest.TestCase):
    def setUp(self):
        self.instance = {"instance_id": "instance", "current_release_id": "release", "target": "existing-server"}
        self.status = {"schema": STATUS_SCHEMA, "instance_id": "instance", "release_id": "release",
                       "installed": True, "live": True, "ready": True}

    def test_remote_connection_contains_only_address_and_browser_authentication(self):
        with patch("deployment.handoff.inspect_instance", return_value=self.instance):
            result = viewer_connection(Path("/instance"), "https://brain.example/", self.status, owner_setup_complete=True)
        self.assertEqual(result["endpoint"], "https://brain.example")
        self.assertEqual(result["workspace_url"], "https://brain.example/cockpit")
        self.assertEqual(result["owner_setup"], "complete")
        self.assertFalse(result["contains_credential"])
        self.assertFalse(result["agent_authorized"])
        self.assertNotIn("client_command_argv", result)
        self.assertNotIn("docker", " ".join(result["desktop_requires"]).lower())

    def test_pending_owner_is_not_reported_as_authorized(self):
        with patch("deployment.handoff.inspect_instance", return_value=self.instance):
            result = viewer_connection(Path("/instance"), "https://brain.example", self.status, owner_setup_complete=False)
        self.assertEqual(result["owner_setup"], "required")

    def test_offline_or_other_instance_does_not_emit_connection(self):
        with patch("deployment.handoff.inspect_instance", return_value=self.instance):
            for status in [{**self.status, "ready": False}, {**self.status, "instance_id": "another"}]:
                with self.assertRaises(HandoffError):
                    viewer_connection(Path("/instance"), "https://brain.example", status, owner_setup_complete=True)

    def test_connection_origins_reject_credentials_and_empty_url_delimiters(self):
        for origin in ["http://remote.example", "https://brain.example?", "https://brain.example#",
                       "https://owner:secret@brain.example", "https://brain.example:0",
                       "https://brain.example/path", "https://brain.example\n", "https://brain.example\\evil"]:
            with self.subTest(origin=origin), self.assertRaises(HandoffError):
                validated_endpoint(origin, "existing-server")

    def test_connection_cli_has_a_human_card_and_stable_json_without_secrets(self):
        from deployment.contextoctopus import main

        with patch("deployment.handoff.inspect_instance", return_value=self.instance):
            connection = viewer_connection(Path("/instance"), "https://brain.example", self.status, owner_setup_complete=True)
        for arguments in [[], ["--json"]]:
            output = io.StringIO()
            with patch("deployment.contextoctopus._viewer_connection", return_value=connection), contextlib.redirect_stdout(output):
                result = main(["connection", "--target", "existing-server", "--instance-root", "/instance", *arguments])
            self.assertEqual(result, 0)
            if arguments:
                self.assertEqual(json.loads(output.getvalue()), connection)
            else:
                self.assertIn("OC address: https://brain.example", output.getvalue())
                self.assertIn("Windows / Mac:", output.getvalue())

    def test_connection_cli_failure_is_nonzero_and_does_not_advertise_an_origin(self):
        from deployment.contextoctopus import main

        output = io.StringIO()
        with patch("deployment.contextoctopus._viewer_connection", side_effect=HandoffError("instance offline")), contextlib.redirect_stdout(output):
            result = main(["connection", "--target", "existing-server", "--instance-root", "/instance", "--json"])
        self.assertEqual(result, 1)
        failure = json.loads(output.getvalue())
        self.assertFalse(failure["ok"])
        self.assertNotIn("endpoint", failure)
