from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
import zipfile

from desktop import runtime
from distribution.client import product_rpc
from distribution.package.build_product_bridge import build
from desktop.runtime_tests.test_machine_grid import CenterTransport, ProviderRunner
from desktop.runtime_tests.test_runtime import EffectsDouble, ROOT


class ProductBridgeTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix=".oc-bridge-tests-", dir=ROOT)
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.home = self.root / "wsl-home"
        self.provider = ProviderRunner(self.home)
        self.provider.launcher.unlink()
        self.network = CenterTransport()
        self.bundle = self.root / "bundle"
        resource = self.bundle / "distribution" / "cli"
        resource.mkdir(parents=True)
        (resource / "oc-product.pyz").write_text("owned resource; subprocess simulated")
        # Reuse the repository-owned facade. Creating a disposable .ps1 adds
        # script-scanner lifetime to cleanup although this runner never runs it.
        self.bridge_root = self.root / "extracted"
        self.bridge_root.mkdir()
        (self.bridge_root / "bridge_main.py").write_text("owned MCP entry; subprocess simulated")
        self.client = product_rpc.ProductEffects(
            bridge_root=self.bridge_root, client_root=self.home / ".oc" / "client",
            run=self.provider, http=self.network.request,
        )
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(mock.patch("distribution.client.state.layout.credential_lock",
                                            side_effect=lambda layout: contextlib.nullcontext()))
        if os.name == "nt":
            self.stack.enter_context(mock.patch("distribution.client.connection._private_value",
                                                side_effect=lambda p: runtime._private_read(p).decode().strip()))
            self.stack.enter_context(mock.patch("distribution.client.mcp_registration._read",
                                                side_effect=lambda p: json.loads(runtime._private_read(p))))
        self.commands = []
        def windows_runner(command, **kwargs):
            self.commands.append(command)
            self.assertIn("product-rpc", command)
            request = kwargs["input_bytes"]
            output = io.StringIO()
            with mock.patch.object(runtime.sys, "platform", "linux"), mock.patch("shutil.which", return_value=None):
                code = product_rpc.main([], bridge_root=self.bridge_root, effects=self.client,
                                        stdin=io.BytesIO(request), stdout=output)
            return subprocess.CompletedProcess(command, code, output.getvalue(), "")
        self.effects = runtime.Effects(client_root=self.root / "native-client",
                                       run=windows_runner, http=self.network.request)
        self.state = self.root / "native-product"

    def call(self, action, **inputs):
        with mock.patch.object(runtime.sys, "platform", "win32"), mock.patch.object(runtime.sys, "_MEIPASS", str(self.bundle), create=True), mock.patch.object(Path, "home", return_value=self.home), mock.patch("shutil.which", side_effect=lambda name: str(self.root / name)):
            return runtime.dispatch({"action": action, "input": inputs, "stateRoot": str(self.state)}, self.effects)

    def test_fresh_windows_join_resume_register_execute_stop_and_revoke(self):
        pending = self.call("join", confirmed=True, endpoint="https://brain.example")
        self.assertTrue(pending["ok"], pending)
        self.assertEqual(pending["result"]["phase"], "authorization-required")
        self.assertEqual(self.network.start_count, 1)
        for action in ("status", "connect-agent"):
            result = self.call(action, **({"agent": "mcp"} if action == "connect-agent" else {}))
            self.assertTrue(result["ok"], result)
            self.assertIn("verificationUrl", result["result"]["authorization"])
        self.assertEqual(self.network.start_count, 1)
        registered = self.call("connect-agent", agent="claude-code", code="ABCD-EFGH-JKLM")
        self.assertTrue(registered["ok"], registered)
        self.assertEqual(registered["result"]["registration"]["transport"]["command"], "wsl.exe")
        self.assertEqual(registered["result"]["phase"], "ready")
        self.assertFalse(self.provider.launcher.exists())
        targets = {registered["result"]["target"]}
        for target in ("codex", "mcp"):
            added = self.call("connect-agent", agent=target)
            self.assertTrue(added["ok"], added)
            targets.add(added["result"]["target"])
        self.assertEqual(targets, {"claude-code", "codex", "mcp"})
        runtime._write_json(self.client.client_root / "components" / "omnigent-host" / "config.json",
                            {"schema": "oc.omnigent-host-config/1", "server_url": "https://execution.example"})
        for _ in range(2):
            enabled = self.call("enable-execution", confirmed=True)
            self.assertTrue(enabled["ok"], enabled)
            self.assertTrue(enabled["result"]["execution"]["owned"])
        self.assertEqual(self.provider.connect_count, 1)
        self.assertTrue(self.call("disable-execution")["ok"])
        self.assertEqual(self.provider.stop_count, 1)
        self.assertTrue(self.call("disconnect", confirmed=True)["ok"])
        self.assertEqual(self.call("status")["result"]["phase"], "unconfigured")
        self.assertEqual(self.network.exchange_count, 1)
        self.assertFalse((self.client.client_root / "credentials" / "client-device").exists())
        self.assertFalse(any("--code" in c or "--force" in c or "ABCD-EFGH-JKLM" in c for c in self.commands))
        facade = (ROOT / "distribution" / "cli" / "oc.ps1").resolve()
        self.assertTrue(all(Path(c[c.index("-File") + 1]).resolve() == facade for c in self.commands))
        self.assertFalse((self.bundle / "distribution" / "cli" / "oc.ps1").exists())
        self.assertNotIn("PRIVATE", json.dumps(registered))

    def test_fresh_posix_register_installs_owned_packaged_mcp_launcher(self):
        native_home = self.root / "native-home"
        effects = runtime.Effects(client_root=native_home / ".oc" / "client",
                                  http=self.network.request, run=self.provider)
        state = self.root / "posix-product"
        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.object(runtime.sys, "platform", "linux"))
            stack.enter_context(mock.patch.object(Path, "home", return_value=native_home))
            stack.enter_context(mock.patch("shutil.which", return_value=None))
            if os.name == "nt":
                stack.enter_context(mock.patch("distribution.apply.package_applier.healthy", side_effect=lambda saved, root: all(
                    (root / row["path"]).is_file()
                    and "sha256:" + hashlib.sha256((root / row["path"]).read_bytes()).hexdigest() == row["digest"]
                    for row in saved["owned_files"])))
            def invoke(action, **inputs):
                return runtime.dispatch({"action": action, "input": inputs, "stateRoot": str(state)}, effects)
            self.assertTrue(invoke("join", confirmed=True, endpoint="https://brain.example")["ok"])
            registered = invoke("connect-agent", agent="mcp", code="ABCD-EFGH-JKLM")
            self.assertTrue(registered["ok"], registered)
            launcher = effects.client_root / "bin" / "oc-mcp"
            self.assertTrue(launcher.is_file())
            self.assertIn("--mcp-proxy", launcher.read_text())
            self.assertTrue((effects.client_root / "installations" / "product-mcp-launcher" / "user.json").is_file())
            first = launcher.read_bytes()
            self.assertTrue(invoke("connect-agent", agent="codex")["ok"])
            for _ in range(3):
                self.assertTrue(invoke("connect-agent", agent="mcp")["ok"])
            self.assertEqual(self.network.hand_count, 1)
            self.assertEqual(first, launcher.read_bytes())
            self.assertFalse((native_home / ".local" / "bin" / "oc").exists())

    def test_bridge_archive_is_owned_code_not_client_credentials(self):
        target = self.root / "oc-product.pyz"
        build(target)
        with zipfile.ZipFile(target) as archive:
            names = archive.namelist()
            self.assertIn("desktop/runtime.py", names)
            self.assertIn("distribution/client/product_rpc.py", names)
            self.assertIn("hands/adapters/agents.json", names)
            self.assertNotIn("credentials", " ".join(names))
            compile(archive.read("__main__.py"), "<bridge-bootstrap>", "exec")

    def test_structured_bridge_rejects_unknown_fields_and_hides_failures(self):
        for request in (
            {"action": "check", "input": {"endpoint": "https://brain.example", "command": "secret"}},
            {"action": "set-execution", "input": {"endpoint": "https://brain.example", "enabled": "yes"}},
        ):
            output = io.StringIO()
            code = product_rpc.main([], effects=self.client, stdin=io.BytesIO(json.dumps(request).encode()), stdout=output)
            self.assertEqual(code, 1)
            self.assertFalse(json.loads(output.getvalue())["ok"])
            self.assertNotIn("secret", output.getvalue())

    def test_windows_create_uses_digest_pinned_existing_installer_route(self):
        image = "oc.enjoyapier.cloud/contextoctopus/personal/installer@sha256:" + "a" * 64
        (self.bundle / "personal-release.json").write_text(json.dumps({
            "releaseUrl": "https://releases.contextoctopus.com/personal.tar",
            "installerImage": image, "installerVersion": "1.2.3",
        }))
        config = self.root / "private-instance.json"
        runtime._write_json(config, {"schema": "contextoctopus.instance-config/1",
                                     "environment": {"MODEL_KEY": "PRIVATE_MODEL_KEY"}})
        docker = EffectsDouble()
        original = self.client.run
        requests, launchers = [], []
        def container_runner(command, cwd=None, **options):
            if command[:1] == ["/bin/bash"] and "--product-bridge" in command:
                launchers.append(Path(command[1]).read_text())
                request = json.loads(options["input_bytes"])
                requests.append(request)
                self.assertNotIn("PRIVATE_MODEL_KEY", " ".join(command))
                output = io.StringIO()
                code = product_rpc.main(["--deployment-worker"], effects=docker,
                                        stdin=io.BytesIO(options["input_bytes"]), stdout=output)
                return subprocess.CompletedProcess(command, code, output.getvalue(), "")
            return original(command, cwd, **options)
        self.client.run = container_runner
        with mock.patch.object(runtime.sys, "frozen", True, create=True), mock.patch.object(runtime.sys, "executable", str(self.bundle / "oc-runtime.exe")):
            created = self.call("create", confirmed=True, configFile=str(config))
            self.assertTrue(created["ok"], created)
            self.assertEqual(created["result"]["mode"], "create")
            self.assertEqual(created["result"]["phase"], "authorization-required")
            self.assertTrue(created["result"]["local"]["installed"])
            self.assertTrue(self.call("create", confirmed=True)["ok"])
            self.assertEqual(docker.calls.count("install"), 1)
            saved = json.loads((self.state / "state.json").read_bytes())
            self.assertEqual(saved["installerImage"], image)
            self.assertEqual(self.call("stop")["result"]["phase"], "stopped")
            self.assertTrue(self.call("disconnect", confirmed=True)["ok"])
        self.assertTrue(all(image in source and "--cap-drop ALL" in source and "--deployment-worker" in source
                            for source in launchers))
        install = next(r for r in requests if r["action"] == "deployment-install")
        installed_root = Path(install["input"]["root"])
        self.assertEqual((installed_root / "preserved-data").read_text(), "user-owned")
        self.assertEqual(install["input"]["instanceId"], saved["instanceId"])
        self.assertFalse(any(self.home.rglob("input-*/instance.json")))
        self.assertNotIn("PRIVATE_MODEL_KEY", json.dumps(created))

    def test_failed_windows_install_preflight_cannot_configure_success(self):
        image = "oc.enjoyapier.cloud/contextoctopus/personal/installer@sha256:" + "b" * 64
        (self.bundle / "personal-release.json").write_text(json.dumps({
            "releaseUrl": "https://releases.contextoctopus.com/personal.tar",
            "installerImage": image, "installerVersion": "1.2.3",
        }))
        config = self.root / "config.json"
        runtime._write_json(config, {"schema": "contextoctopus.instance-config/1", "environment": {}})
        docker = EffectsDouble()
        docker.failure = "prepare_create"
        def failed_runner(command, cwd=None, **kwargs):
            output = io.StringIO()
            code = product_rpc.main(["--deployment-worker"], effects=docker,
                                    stdin=io.BytesIO(kwargs["input_bytes"]), stdout=output)
            return subprocess.CompletedProcess(command, code, output.getvalue(), "")
        self.client.run = failed_runner
        with mock.patch.object(runtime.sys, "frozen", True, create=True), mock.patch.object(runtime.sys, "executable", str(self.bundle / "oc-runtime.exe")):
            result = self.call("create", confirmed=True, configFile=str(config))
        self.assertFalse(result["ok"])
        self.assertFalse((self.state / "state.json").exists())
        self.assertNotIn("install", docker.calls)
        self.assertNotIn("PRIVATE", json.dumps(result))

    def test_failed_host_link_retains_attested_activation_for_scoped_stop(self):
        self.assertTrue(self.call("join", confirmed=True, endpoint="https://brain.example")["ok"])
        self.assertTrue(self.call("connect-agent", agent="mcp", code="ABCD-EFGH-JKLM")["ok"])
        runtime._write_json(self.client.client_root / "components" / "omnigent-host" / "config.json",
                            {"schema": "oc.omnigent-host-config/1", "server_url": "https://execution.example"})
        original = self.client.http
        def denied_link(endpoint, path, **kwargs):
            if path == "/v1/hands/host-links":
                return 403, {}
            return original(endpoint, path, **kwargs)
        self.client.http = denied_link
        result = self.call("enable-execution", confirmed=True)
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"]["code"], "provider_authorization_required")
        saved = json.loads((self.state / "state.json").read_bytes())
        self.assertEqual(saved["executionReceipt"]["hostId"], self.provider.host_id)
        self.assertTrue(self.provider.online)
        self.assertTrue(self.call("disable-execution")["ok"])
        self.assertEqual(self.provider.stop_count, 1)

    def test_native_target_entries_preserve_unowned_config_and_other_settings(self):
        from distribution.client.host_registration import register, remove_all
        home, client = self.root / "host-configs", self.root / "native-receipts"
        home.mkdir()
        claude = home / ".claude.json"
        claude.write_text(json.dumps({"other": True, "mcpServers": {"unrelated": {"command": "external"}}}))
        declaration = {"schema": "oc.host-mcp-registration/1", "name": "oc-app",
                       "transport": {"type": "stdio", "command": "owned-oc", "args": ["--mcp-proxy"]}}
        for target in ("claude-code", "codex", "mcp"):
            self.assertEqual(register(target, declaration, client_root=client, home=home)["registrationState"], "registered")
        remove_all(client_root=client, home=home)
        value = json.loads(claude.read_text())
        self.assertTrue(value["other"])
        self.assertIn("unrelated", value["mcpServers"])
        self.assertNotIn("oc-app", value["mcpServers"])
        claude.write_text(json.dumps({"mcpServers": {"oc-app": {"command": "not-owned"}}}))
        before = claude.read_bytes()
        with self.assertRaises(RuntimeError):
            register("claude-code", declaration, client_root=client, home=home)
        self.assertEqual(before, claude.read_bytes())


if __name__ == "__main__":
    unittest.main()
