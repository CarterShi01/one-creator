"""Offline startup contracts. No Docker, credentials, inference or live Homes."""
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
import yaml
from hermes.mock_bootstrap import prepare
from hermes.mock_runtime import render, ROLES, DIRECT_DEPENDENCIES
from hermes.instances.contexture_surface import validate_contexture_surface
from hermes.reported import EvidenceOutbox, migrate_legacy_instance


class StartupTests(unittest.TestCase):
    def test_role_profiles_keep_valid_contexture_selection(self):
        selections = {"cron": "team,work,project/resource/read", "team": "team",
                      "information": "automation/sources,team,project,work"}
        with tempfile.TemporaryDirectory() as folder:
            for role, selection in selections.items():
                home = Path(folder) / role
                with patch.dict(os.environ, {"OC_" + role.upper() + "_MODEL": "offline",
                        "OC_" + role.upper() + "_MODEL_BASE_URL": "https://router.invalid/v1"}):
                    prepare(role, home)
                value = yaml.safe_load((home / "config.yaml").read_text())
                validate_contexture_surface(value["mcp_servers"]["oc-app"],
                                           selection=selection, instance=role)

    def test_migrated_public_mcp_profile_is_normalized_without_losing_user_config(self):
        with tempfile.TemporaryDirectory() as folder:
            state = Path(folder)
            home = state / "home"
            home.mkdir()
            (home / "config.yaml").write_text(yaml.safe_dump({
                "user_setting": {"preserve": True},
                "mcp_servers": {"oc-app": {
                    "url": "https://legacy.invalid/mcp",
                    "protocol": "sse",
                    "headers": {"Contexture-Select": "notebook,team/notebook-editor"},
                    "tools": {"include": ["legacy_tool"], "resources": True, "prompts": True},
                }},
            }))
            outbox = EvidenceOutbox(
                state / "receipts/provider-evidence.sqlite3", "hermes-mock", "resource")
            outbox.put("legacy-capability", "capability", "oc-app", {"state": "ready"})
            with patch.dict(os.environ, {
                    "OC_INFORMATION_MODEL": "offline",
                    "OC_INFORMATION_MODEL_BASE_URL": "https://router.invalid/v1",
                    "OC_MCP_URL": "https://oc.invalid/mcp",
                    "OC_TOKEN": "ordinary-role-token",
            }):
                prepare("information", home)
            value = yaml.safe_load((home / "config.yaml").read_text())
            self.assertEqual(value["user_setting"], {"preserve": True})
            validate_contexture_surface(value["mcp_servers"]["oc-app"],
                                       selection="automation/sources,team,project,work", instance="information")
            pending = EvidenceOutbox(
                state / "receipts/provider-evidence.sqlite3", "hermes-mock", "information"
            ).pending()
            self.assertEqual([row["instance"] for row in pending], ["information"])

    def test_delivered_legacy_outbox_cannot_be_rebound(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "provider-evidence.sqlite3"
            outbox = EvidenceOutbox(path, "hermes-mock", "resource")
            outbox.put("accepted", "capability", "oc-app", {"state": "ready"})
            db = sqlite3.connect(path)
            try:
                db.execute("UPDATE evidence SET acknowledged=1")
                db.commit()
            finally:
                db.close()
            with self.assertRaisesRegex(ValueError, "delivered legacy evidence"):
                migrate_legacy_instance(path, "hermes-mock", "resource", "cron")
            EvidenceOutbox(path, "hermes-mock", "resource")

    def test_agent_and_direct_dependency_entrypoints_environment_and_mounts(self):
        services = render()["services"]
        self.assertEqual(len(services), 12)
        self.assertNotIn("notebook-hermes", services)
        for role in ROLES:
            name = "hermes-agent" if role == "conversation" else role + "-hermes"
            service = services[name]
            env = service["environment"]
            self.assertEqual(service["user"], "${UID:-1000}:${GID:-1000}")
            self.assertEqual(service["command"], ["/one-creator/hermes/mock_bootstrap.py", role])
            self.assertEqual(service["entrypoint"], ["/opt/hermes/.venv/bin/python"])
            self.assertIn("/one-creator", env["PYTHONPATH"])
            self.assertIn("HERMES_" + role.upper() + "_OC_TOKEN", env["OC_TOKEN"])
            self.assertIn("OC_" + role.upper() + "_MODEL", env)
            target = ":/home/hermes/.hermes" if role == "conversation" else ":/state"
            self.assertTrue(any(role + target in mount for mount in service["volumes"]))
            self.assertNotIn("OC_MAINTENANCE_KEY", env)
        self.assertEqual(services["hermes-webui"]["depends_on"],
                         {"hermes-agent": {"condition": "service_healthy"}})
        self.assertEqual(services["hermes-agent"]["healthcheck"]["start_period"], "120s")
        self.assertEqual(services["hermes-webui"]["healthcheck"]["start_period"], "300s")
        for name in ("conversation-reporter", "mock-facade"):
            self.assertTrue(services[name]["read_only"])
            self.assertEqual(services[name]["command"][0], "-m")
        for name in DIRECT_DEPENDENCIES:
            self.assertEqual(services[name]["networks"], ["mock"])
            self.assertNotIn("container_name", services[name])
        self.assertEqual(services["n8n"]["profiles"], ["n8n"])
        self.assertNotIn("profiles", services["langbot"])
        self.assertIn("/langbot:/app/data", services["langbot"]["volumes"][0])
        self.assertIn("/rsshub-poller:/state", services["rsshub-poller"]["volumes"][1])
