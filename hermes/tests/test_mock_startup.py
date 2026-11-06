"""Offline startup contracts. No Docker, credentials, inference or live Homes."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import yaml
from hermes.mock_bootstrap import prepare
from hermes.mock_runtime import render, ROLES, DIRECT_DEPENDENCIES
from hermes.instances.contexture_surface import validate_contexture_surface


class StartupTests(unittest.TestCase):
    def test_role_profiles_keep_valid_contexture_selection(self):
        selections = {"cron": "team,work,project/resource/read", "team": "team",
                      "information": "information,team,goal,project,work,notebook,memory",
                      "notebook": "notebook"}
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
            home = Path(folder)
            (home / "config.yaml").write_text(yaml.safe_dump({
                "user_setting": {"preserve": True},
                "mcp_servers": {"oc-app": {
                    "url": "https://legacy.invalid/mcp",
                    "protocol": "sse",
                    "headers": {"Contexture-Select": "notebook,team/notebook-editor"},
                    "tools": {"include": ["legacy_tool"], "resources": True, "prompts": True},
                }},
            }))
            with patch.dict(os.environ, {
                    "OC_NOTEBOOK_MODEL": "offline",
                    "OC_NOTEBOOK_MODEL_BASE_URL": "https://router.invalid/v1",
                    "OC_MCP_URL": "https://oc.invalid/mcp",
                    "OC_TOKEN": "ordinary-role-token",
            }):
                prepare("notebook", home)
            value = yaml.safe_load((home / "config.yaml").read_text())
            self.assertEqual(value["user_setting"], {"preserve": True})
            validate_contexture_surface(value["mcp_servers"]["oc-app"],
                                       selection="notebook", instance="notebook")

    def test_agent_and_direct_dependency_entrypoints_environment_and_mounts(self):
        services = render()["services"]
        self.assertEqual(len(services), 13)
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
