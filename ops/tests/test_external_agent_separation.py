"""Current product deployment contract; no legacy Hermes image ownership."""
import unittest
from pathlib import Path
from unittest import mock
import tempfile
import yaml
from ops import generate_runtime
from ops.deploy.oc import build_plan
from ops.generate_runtime import compile_environment
from ops import source_manager


class DeploySeparationTests(unittest.TestCase):
    def test_default_plan(self):
        plan = build_plan("core", [])
        self.assertEqual([p.id for p in plan.projects],
                         ["one-creator", "agentgateway", "windows-bridges", "openviking"])
        self.assertEqual(set(plan.source_ids), {"omnigent", "contexture"})
        self.assertEqual(plan.post_apply, ("host-cron",))
        self.assertFalse(any("HERMES" in key or "CRON_MODEL" in key for key in plan.required_env))
        self.assertFalse(plan.managed_build_bases)

    def test_core_source_ids_and_paths_exclude_hermes(self):
        locks = source_manager.load_locks("core")
        self.assertTrue(locks)
        for lock in locks:
            self.assertNotIn("hermes", lock.id.lower())
            for path in (lock.source_file, lock.checkout, lock.build_path, *lock.patches):
                self.assertNotIn("hermes", path.relative_to(generate_runtime.ROOT).as_posix().lower())
        artifacts = compile_environment("core")
        import json
        for name in ("manifest.json", "deployment-plan.json"):
            document = next(json.loads(v) for k, v in artifacts.items() if k.endswith("/" + name))
            self.assertEqual(document["source_locks"], [
                lock.source_file.relative_to(generate_runtime.ROOT).as_posix() for lock in locks
            ])
            self.assertFalse(any("hermes" in path.lower() for path in document["source_locks"]))

    def test_compile_core_in_memory(self):
        artifacts = compile_environment("core")
        stack = next(content for path, content in artifacts.items() if path.endswith("stack.yml"))
        import yaml
        services = yaml.safe_load(stack)["services"]
        self.assertNotIn("hermes-agent", services)
        self.assertNotIn("cron-hermes", services)
        self.assertIn("cli-proxy-api", services)
        self.assertIn("omnigent-server", services)
        self.assertFalse(any("hermes" in name or name == "n8n" for name in services))
        import json
        plan = next(json.loads(content) for path, content in artifacts.items() if path.endswith("deployment-plan.json"))
        self.assertNotIn("information-connectors", plan["optional_features"])
        self.assertNotIn("n8n", plan["optional_features"])

    def test_network_attachments_and_external_gateway(self):
        artifacts = compile_environment("core")
        stack = yaml.safe_load(next(v for k, v in artifacts.items() if k.endswith("stack.yml")))
        self.assertEqual(set(stack["networks"]), {"oc-runtime-net"})
        network = stack["networks"]["oc-runtime-net"]
        self.assertEqual(network["driver"], "bridge")
        self.assertNotIn("external", network)
        gateway = yaml.safe_load((generate_runtime.ROOT /
            "substrate/tool_access/gateway/docker-compose.agentgateway.yml").read_text())
        self.assertEqual(gateway["networks"]["oc-runtime-net"],
                         {"external": True, "name": network["name"]})
        for owner, document in (("core", stack), ("gateway", gateway)):
            generate_runtime.validate_service_networks(document["services"], document["networks"], owner)
            for service in document["services"].values():
                self.assertNotIn("hermes-net", service.get("networks") or [])

    def test_undeclared_network_rejected_list_and_mapping(self):
        for attachments in (["missing"], {"missing": {"aliases": ["api"]}}):
            with self.assertRaisesRegex(ValueError, "undeclared Compose networks"):
                generate_runtime.validate_service_networks({"api": {"networks": attachments}}, {}, "fixture")
        with self.assertRaisesRegex(ValueError, "mutually exclusive"):
            generate_runtime.validate_service_networks(
                {"api": {"network_mode": "host", "networks": ["shared"]}}, {"shared": {}}, "fixture")

    def test_compiler_rejects_undeclared_and_conflicting_networks(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            selection = {"network": "oc-runtime-net", "units": [{"id": "fixture", "fragment": "unit.yaml"}]}
            (root / "fixture.yaml").write_text(yaml.safe_dump(selection))
            for fragment, message in (
                ({"services": {"api": {"networks": ["typo-net"]}}}, "undeclared Compose networks"),
                ({"networks": {"oc-runtime-net": {"driver": "overlay"}}}, "conflicting Compose network"),
            ):
                (root / "unit.yaml").write_text(yaml.safe_dump(fragment))
                with mock.patch.object(generate_runtime, "ROOT", root), mock.patch.object(
                    generate_runtime, "ENVIRONMENTS", root
                ), mock.patch.object(source_manager, "load_locks", return_value=[]):
                    with self.assertRaisesRegex(ValueError, message):
                        compile_environment("fixture")

    def test_hermes_target_cannot_resolve_in_core(self):
        from ops.deploy import oc
        def config(command, **kwargs):
            project = command[command.index("-p") + 1]
            return __import__("json").dumps({"services": {
                "oc-app": {"image": "example/product:1"}
            } if project == "one-creator" else {}})
        with mock.patch.object(oc, "_run", side_effect=config):
            with self.assertRaisesRegex(oc.DeployError, "unknown --image target"):
                oc._image_targets(build_plan("core", []), Path("/not-read"), ("one-creator/hermes-agent:cc",))

    def test_legacy_provision_no_access(self):
        from pathlib import Path
        from ops.deploy import provision_information, provision_notebook
        for module in (provision_information, provision_notebook):
            with self.assertRaisesRegex(RuntimeError, "Legacy provisioning disabled"):
                module.provision(Path("/nonexistent/private-env-must-not-be-read"))
        from ops.deploy.oc import _reconcile_cron_schedules, DeployError
        with self.assertRaisesRegex(DeployError, "Legacy Hermes migration disabled"):
            _reconcile_cron_schedules(build_plan("core", []), Path("/private-not-read"))