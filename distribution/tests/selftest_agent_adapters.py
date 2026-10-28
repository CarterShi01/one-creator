"""Adapter extensibility, pinned preparation and Host-owned session contracts."""
from __future__ import annotations

import ast
import hashlib
import io
import json
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch, Mock

from hands.adapters.catalog import DEFAULT_MANIFEST, adapter, adapters
from distribution.client.agent_runtime import (
    ProviderSessions, agent_bundle, runtime_facts, prepare, sandbox_facts, managed_terminal_facts,
)
from distribution.client.omnigent_host import HostLifecycle, UPSTREAM_COMMIT, read_agent_extras


class FakeSessions(ProviderSessions):
    def __init__(self):
        self.server = "https://provider.example.test"
        self.calls = []
        self.snapshot = {"id": "session-1", "host_id": "host-1", "harness": "copilot",
            "status": "idle", "labels": {"oc.client.host": "host-1", "oc.client.session": "1"}}

    def host_ref(self):
        return "host-1"

    def check(self, name):
        return {"dependencies_available": True, "host_online": True,
                "provider_reported_readiness": True, "sandbox_dependencies_available": True,
                "managed_terminal_dependencies_available": True}

    def request(self, method, path, **kwargs):
        self.calls.append((method, path, kwargs))
        return {"session_id": "session-1"} if path == "/v1/sessions" else self.snapshot


class AdapterTests(unittest.TestCase):
    def test_every_adapter_uses_one_of_two_strategies(self):
        self.assertEqual(adapter("github-copilot").launch_arguments(), ["run", "--harness", "copilot"])
        self.assertEqual(adapter("cc").launch_arguments(), ["claude"])
        self.assertEqual(adapter("copilot").resume, "provider")

    def test_custom_manifest_needs_no_engine_branch(self):
        data = json.loads(DEFAULT_MANIFEST.read_text())
        custom = dict(data["agents"][-1], id="example", name="example", aliases=[],
                      harness="example-sdk", harnesses=["example-sdk"], modules=[], extras=[])
        data["agents"].append(custom)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "adapters.json"
            path.write_text(json.dumps(data))
            self.assertEqual(adapter("example", path).launch_arguments(), ["run", "--harness", "example-sdk"])
            custom["name"] = "copilot"
            data["agents"][-1] = custom
            path.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError, "ambiguous"):
                adapters(path)

    def test_shell_templates_are_rejected(self):
        data = json.loads(DEFAULT_MANIFEST.read_text())
        for value in ["sh -c", "/tmp/run", "claude;id", "$(id)"]:
            data["agents"][0]["entrypoint"] = value
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "adapters.json"
                path.write_text(json.dumps(data))
                with self.assertRaises(ValueError):
                    adapters(path)

    def test_sdk_absence_is_not_ready(self):
        with patch("distribution.client.agent_runtime.importlib.util.find_spec", return_value=None):
            facts = runtime_facts("copilot")
        self.assertFalse(facts["dependencies_available"])
        self.assertEqual(facts["authorization"], "not-verified")
        self.assertEqual(facts["execution"], "not-verified")

    def test_default_sandbox_dependency_is_shared_and_fail_closed(self):
        with patch("distribution.client.agent_runtime.sys.platform", "linux"), patch(
            "distribution.client.agent_runtime.shutil.which", return_value=None
        ):
            facts = sandbox_facts()
        self.assertEqual(facts["sandbox"], "linux_bwrap")
        self.assertFalse(facts["sandbox_dependencies_available"])
        provider = FakeSessions()
        for item in adapters():
            with patch.object(provider, "check", return_value={
                **provider.check(item.name), "sandbox_dependencies_available": False,
            }), tempfile.TemporaryDirectory() as tmp:
                with self.assertRaisesRegex(RuntimeError, "sandbox dependencies"):
                    provider.create(item.name, tmp, request_id="no-sandbox")
        self.assertEqual(provider.calls, [])

    def test_managed_terminal_version_boundaries_follow_provider_minimum(self):
        # The pinned Provider parser normalizes suffixes (3.2a -> (3, 2)).
        for version, expected in [((3, 2), False), ((3, 3), True), ((3, 4), True), (None, None)]:
            with self.subTest(version=version), patch(
                "distribution.client.agent_runtime._provider_terminal_contract",
                return_value=("native-tui", (3, 3), Mock(return_value=version)),
            ), patch("distribution.client.agent_runtime.sys.platform", "linux"), patch(
                "distribution.client.agent_runtime.shutil.which", return_value="/usr/bin/tmux"
            ):
                facts = managed_terminal_facts("custom-tui")
            self.assertIs(facts["managed_terminal_dependencies_available"], expected)
            self.assertEqual(facts["managed_terminal"]["minimum_version"], "3.3")
            self.assertTrue(facts["managed_terminal"]["required"])

    def test_missing_tmux_fails_without_attempting_installation(self):
        probe = Mock()
        with patch("distribution.client.agent_runtime._provider_terminal_contract",
                   return_value=("native-tui", (3, 3), probe)), patch(
            "distribution.client.agent_runtime.sys.platform", "linux"
        ), patch("distribution.client.agent_runtime.shutil.which", return_value=None):
            facts = managed_terminal_facts("claude-native")
        self.assertFalse(facts["managed_terminal_dependencies_available"])
        self.assertEqual(facts["managed_terminal"]["state"], "binary-missing")
        probe.assert_not_called()

    def test_sdk_and_cli_subprocess_do_not_probe_tmux(self):
        for harness, mode in [("copilot", "sdk-in-process"), ("claude-sdk", "sdk-in-process"),
                              ("pi", "cli-subprocess"), ("custom-server", "native-server")]:
            probe = Mock()
            with self.subTest(harness=harness), patch(
                "distribution.client.agent_runtime._provider_terminal_contract",
                return_value=(mode, (3, 3), probe),
            ), patch("distribution.client.agent_runtime.shutil.which") as which:
                facts = managed_terminal_facts(harness)
            self.assertTrue(facts["managed_terminal_dependencies_available"])
            self.assertFalse(facts["managed_terminal"]["required"])
            probe.assert_not_called()
            which.assert_not_called()

    def test_unreadable_provider_metadata_is_unknown_not_ready(self):
        with patch("distribution.client.agent_runtime._provider_terminal_contract", side_effect=ImportError):
            facts = managed_terminal_facts("unknown-harness")
        self.assertIsNone(facts["managed_terminal_dependencies_available"])
        self.assertEqual(facts["managed_terminal"]["state"], "unknown")

    def test_check_exposes_terminal_failure_and_unverified_execution(self):
        provider = FakeSessions()
        with patch("distribution.client.agent_runtime.runtime_facts", return_value={
            "harness": "claude-native", "dependencies_available": True, "execution": "not-verified",
        }), patch("distribution.client.agent_runtime.sandbox_facts", return_value={
            "sandbox_dependencies_available": True,
        }), patch("distribution.client.agent_runtime.managed_terminal_facts", return_value={
            "managed_terminal": {"required": True, "state": "version-too-low"},
            "managed_terminal_dependencies_available": False,
        }), patch.object(provider, "request", return_value={
            "status": "online", "configured_harnesses": {"claude-native": True},
        }):
            facts = ProviderSessions.check(provider, "claude")
        self.assertFalse(facts["preflight_available"])
        self.assertEqual(facts["execution"], "not-verified")
        self.assertIn("managed-terminal-activation", facts["execution_unverified"])
        self.assertIn("model-turn-and-entitlement", facts["execution_unverified"])

    def test_background_create_rejects_terminal_failure_or_unknown(self):
        provider = FakeSessions()
        for available in (False, None):
            facts = {**provider.check("claude"), "managed_terminal_dependencies_available": available}
            with patch.object(provider, "check", return_value=facts), tempfile.TemporaryDirectory() as tmp:
                with self.assertRaisesRegex(RuntimeError, "Managed terminal prerequisites"):
                    provider.create("claude", tmp, request_id="bad-terminal")
        self.assertEqual(provider.calls, [])

    def test_message_receipt_deduplicates_sdk_delivery_and_checks_body(self):
        provider = FakeSessions()
        with tempfile.TemporaryDirectory() as tmp, patch.object(
            provider, "send", return_value={"queued": True, "item_id": "upstream-generated-id"}
        ) as send:
            state = Path(tmp) / "state.json"
            first = provider.send_once("session-1", "hello", "delivery-1", state)
            second = provider.send_once("session-1", "hello", "delivery-1", state)
            self.assertFalse(first["reused"])
            self.assertTrue(second["reused"])
            with self.assertRaisesRegex(RuntimeError, "different message"):
                provider.send_once("session-1", "changed", "delivery-1", state)
            send.assert_called_once()

    def test_uncertain_sdk_delivery_never_reposts(self):
        provider = FakeSessions()
        with tempfile.TemporaryDirectory() as tmp, patch.object(provider, "send", side_effect=TimeoutError) as send:
            state = Path(tmp) / "state.json"
            with self.assertRaises(TimeoutError):
                provider.send_once("session-1", "hello", "delivery-1", state)
            with self.assertRaisesRegex(RuntimeError, "uncertain"):
                provider.send_once("session-1", "hello", "delivery-1", state)
            send.assert_called_once()

    def test_denied_delivery_is_not_reported_successful(self):
        provider = FakeSessions()
        with tempfile.TemporaryDirectory() as tmp, patch.object(provider, "send", return_value={"queued": False, "denied": True}):
            with self.assertRaisesRegex(RuntimeError, "did not accept"):
                provider.send_once("session-1", "hello", "delivery-1", Path(tmp) / "state.json")

    def test_same_bundle_builder_for_all_adapters(self):
        for item in adapters():
            with tarfile.open(fileobj=io.BytesIO(agent_bundle(item.name))) as archive:
                self.assertEqual(archive.getnames(), ["config.yaml"])
                spec = json.load(archive.extractfile("config.yaml"))
                self.assertEqual(spec["executor"]["config"]["harness"], item.harness)
                self.assertEqual(spec["os_env"]["cwd"], ".")
                self.assertNotIn("auth", spec)

    def test_background_create_is_host_owned_and_idempotent_locally(self):
        provider = FakeSessions()
        with tempfile.TemporaryDirectory() as tmp:
            journal = Path(tmp) / "requests" / "request-1.json"
            created = provider.create("copilot", tmp, request_id="request-1", journal=journal)
            metadata = json.loads(provider.calls[0][2]["data"]["metadata"])
            self.assertEqual(metadata["host_id"], "host-1")
            self.assertEqual(metadata["host_type"], "external")
            self.assertEqual(metadata["workspace"], str(Path(tmp).resolve()))
            self.assertTrue(created["resident"])
            again = provider.create("copilot", tmp, request_id="request-1", journal=journal)
            self.assertTrue(again["reused"])
            self.assertEqual(sum(path == "/v1/sessions" for _, path, _ in provider.calls), 1)

    def test_uncertain_create_never_reposts(self):
        provider = FakeSessions()
        with tempfile.TemporaryDirectory() as tmp:
            journal = Path(tmp) / "request.json"
            with patch.object(provider, "request", side_effect=TimeoutError):
                with self.assertRaises(TimeoutError):
                    provider.create("copilot", tmp, request_id="request-1", journal=journal)
            with self.assertRaisesRegex(RuntimeError, "uncertain"):
                provider.create("copilot", tmp, request_id="request-1", journal=journal)
            self.assertEqual(provider.calls, [])

    def test_background_control_rejects_other_hosts(self):
        provider = FakeSessions()
        provider.snapshot["labels"]["oc.client.host"] = "other-host"
        with self.assertRaises(RuntimeError):
            provider.send("session-1", "hello", "delivery-1")
        self.assertFalse(any(method == "POST" for method, _, _ in provider.calls))

    def test_actual_host_must_match_even_with_matching_labels(self):
        provider = FakeSessions()
        provider.snapshot["host_id"] = "other-host"
        with self.assertRaises(RuntimeError):
            provider.send("session-1", "hello", "delivery-1")
        self.assertFalse(any(method == "POST" for method, _, _ in provider.calls))

    def test_prepare_preserves_pin_and_receipt_without_service_restart(self):
        distribution = Mock()
        distribution.read_text.return_value = json.dumps({"vcs_info": {"commit_id": UPSTREAM_COMMIT}})
        with tempfile.TemporaryDirectory() as tmp, patch(
            "distribution.client.agent_runtime.importlib.metadata.distribution", return_value=distribution
        ), patch("distribution.client.agent_runtime.shutil.which", return_value="/tools/uv"), patch(
            "distribution.client.agent_runtime.runtime_facts",
            side_effect=[{"dependencies_available": False}, {"dependencies_available": True}]
        ), patch("distribution.client.agent_runtime.subprocess.run") as run:
            state = Path(tmp) / "user.json"
            result = prepare("copilot", state)
            command = run.call_args.args[0]
            self.assertEqual(command[1:3], ["pip", "install"])
            self.assertIn(UPSTREAM_COMMIT, command[-1])
            self.assertIn("omnigent[copilot]", command[-1])
            self.assertEqual(result["prepared_extras"], ["copilot"])
            self.assertEqual(read_agent_extras(state.parent / "agent-extras.json"), ["copilot"])
            run.assert_called_once()

    def test_prepare_rejects_unpinned_provider_before_install(self):
        distribution = Mock()
        distribution.read_text.return_value = json.dumps({"vcs_info": {"commit_id": "wrong"}})
        with tempfile.TemporaryDirectory() as tmp, patch(
            "distribution.client.agent_runtime.importlib.metadata.distribution", return_value=distribution
        ), patch("distribution.client.agent_runtime.subprocess.run") as run:
            with self.assertRaisesRegex(RuntimeError, "lock"):
                prepare("copilot", Path(tmp) / "user.json")
            run.assert_not_called()

    def test_prepare_reuses_receipted_runtime_wheel(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            wheel = root / "omnigent-0.14.0-py3-none-any.whl"
            wheel.write_bytes(b"locked-wheel")
            digest = hashlib.sha256(wheel.read_bytes()).hexdigest()
            state = root / "user.json"
            state.write_text(json.dumps({
                "schema": "oc.omnigent-host-install/1",
                "source_kind": "oc-runtime-wheel",
                "artifact_path": str(wheel),
                "artifact_sha256": digest,
            }))
            distribution = Mock()
            distribution.read_text.return_value = json.dumps({
                "archive_info": {"hashes": {"sha256": digest}},
                "url": wheel.as_uri(),
            })
            with patch(
                "distribution.client.agent_runtime.importlib.metadata.distribution",
                return_value=distribution,
            ), patch(
                "distribution.client.agent_runtime.shutil.which", return_value="/tools/uv"
            ), patch(
                "distribution.client.agent_runtime.runtime_facts",
                side_effect=[{"dependencies_available": False}, {"dependencies_available": True}],
            ), patch("distribution.client.agent_runtime.subprocess.run") as run:
                result = prepare("copilot", state)
            self.assertEqual(result["prepared_extras"], ["copilot"])
            self.assertIn(wheel.as_uri(), run.call_args.args[0][-1])

    def test_upgrade_preserves_optional_extras(self):
        from distribution.tests.selftest_omnigent_host import FakeRun
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / "user.json"
            receipt = Path(tmp) / "agent-extras.json"
            receipt.write_text(json.dumps({"schema": "oc.agent-extras/1", "extras": ["copilot"]}))
            run = FakeRun()
            lifecycle = HostLifecycle(state, Path(tmp) / "config.json", "/tools/omnigent", run=run)
            with patch("distribution.client.omnigent_host.shutil.which", side_effect=lambda name: "/tools/" + name):
                lifecycle.install()
            commands = [cmd for cmd in run.calls if cmd[1:3] == ["tool", "install"]]
            self.assertEqual(len(commands), 1)
            self.assertIn("omnigent[copilot]", commands[0][-1])
            self.assertIn(UPSTREAM_COMMIT, commands[0][-1])
            receipt.write_text(json.dumps({"schema": "oc.agent-extras/1", "extras": ["unknown"]}))
            with self.assertRaises(ValueError):
                read_agent_extras(receipt)

    def test_sdk_launch_reuses_common_lifecycle(self):
        calls = []
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / "config.json"
            config.write_text(json.dumps({"schema": "oc.omnigent-host-config/1", "server_url": "https://provider.example.test"}))
            lifecycle = HostLifecycle(Path(tmp) / "receipt.json", config, "/bin/omnigent",
                run=lambda args, **kwargs: calls.append(args))
            with patch.object(lifecycle, "agent_runtime") as check:
                lifecycle.launch_agent("copilot", ["--resume", "session-1"])
                check.assert_called_once_with(["require", "copilot"])
            self.assertEqual(calls[-1], ["/bin/omnigent", "run", "--harness", "copilot",
                "--server", "https://provider.example.test", "--resume", "session-1"])
            with self.assertRaisesRegex(ValueError, "OC owns"):
                with patch.object(lifecycle, "agent_runtime"):
                    lifecycle.launch_agent("copilot", ["--server", "https://evil.test"])

    def test_client_release_carries_the_catalog(self):
        from distribution.package.build_client import sources
        payload = sources()
        self.assertIn("hands/adapters/agents.json", payload)
        self.assertIn("hands/adapters/catalog.py", payload)
        self.assertEqual(payload["hands/adapters/agents.json"], DEFAULT_MANIFEST.read_bytes())


if __name__ == "__main__":
    unittest.main()
