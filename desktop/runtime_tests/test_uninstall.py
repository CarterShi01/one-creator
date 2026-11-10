"""Uninstall boundaries: scoped effects, preserved recovery, closed protocol."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from desktop import runtime
from desktop.runtime_tests.test_runtime import EffectsDouble, ROOT


class UninstallTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix=".oc-uninstall-tests-", dir=ROOT)
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name) / "product"
        self.effects = EffectsDouble()

    def call(self, action="prepare-uninstall", **inputs):
        return runtime.dispatch({"action": action, "input": inputs,
                                 "stateRoot": str(self.root)}, self.effects)

    def saved(self):
        return json.loads((self.root / "state.json").read_bytes())

    def join(self):
        self.assertTrue(self.call("join", confirmed=True, endpoint="https://brain.example")["ok"])
        self.assertTrue(self.call("connect-agent", agent="mcp", code="ABCD-EFGH-JKLM")["ok"])
        self.effects.calls.clear()

    def assert_error(self, result, code):
        self.assertEqual(result["ok"], False, result)
        self.assertEqual(set(result), {"ok", "error"})
        self.assertEqual(result["error"]["code"], code, result)
        self.assertNotIn("PRIVATE", json.dumps(result))

    def test_strict_confirmation_is_required_before_any_write(self):
        for inputs in ({}, {"confirmed": False}, {"confirmed": 1},
                       {"confirmed": "true"}, {"confirm": True},
                       {"confirmed": True, "force": True}):
            with self.subTest(inputs=inputs):
                result = self.call(**inputs)
                self.assertFalse(result["ok"], result)
                self.assertFalse(self.root.exists())
                self.assertEqual(self.effects.calls, [])

    def test_unconfigured_has_stable_idempotent_safe_result_without_discovery(self):
        for _ in range(2):
            result = self.call(confirmed=True)
            self.assertTrue(result["ok"], result)
            value = result["result"]
            self.assertEqual(set(value), {"prepared", "safeToUninstall", "dataPreserved",
                                         "previousMode", "authority", "state"})
            self.assertEqual(value["authority"], "absent")
            self.assertIsNone(value["previousMode"])
            self.assertTrue(value["safeToUninstall"])
            self.assertEqual(value["state"]["phase"], "unconfigured")
            self.assertEqual(self.effects.calls, [])
            self.assertFalse((self.root / "state.json").exists())

    def test_create_stops_core_preserving_role_and_every_file(self):
        self.assertTrue(self.call("create", confirmed=True)["ok"])
        self.effects.owner_ready = self.effects.authorized_value = True
        before = self.saved()
        config = self.root / "instance" / "private-config"
        config.parent.chmod(0o700)
        runtime._private_write(config, b"PRIVATE-USER-CONFIG")
        self.effects.calls.clear()
        result = self.call(confirmed=True)
        self.assertTrue(result["ok"], result)
        self.assertEqual(self.effects.calls, ["stop"])
        saved = self.saved()
        for name in ("mode", "endpoint", "instanceRoot", "instanceId", "agents"):
            self.assertEqual(saved[name], before[name])
        self.assertTrue(saved["stopped"])
        self.assertEqual(saved["phase"], "stopped")
        self.assertEqual(config.read_bytes(), b"PRIVATE-USER-CONFIG")
        self.assertEqual((self.root / "instance" / "preserved-data").read_text(), "user-owned")
        self.assertEqual(result["result"]["authority"], "preserved")
        self.assertEqual(result["result"]["state"]["mode"], "create")
        self.assertNotIn("execution", result["result"]["state"])
        self.assertNotIn("disconnect", self.effects.calls)
        self.assertTrue(self.call(confirmed=True)["ok"])
        self.assertTrue(self.call("start")["ok"])
        self.assertEqual(self.saved()["mode"], "create")

    def test_create_never_reads_agent_machine_metadata(self):
        created = self.call("create", confirmed=True)
        self.assertTrue(created["ok"], created)
        self.effects.machine_metadata = mock.Mock(side_effect=AssertionError("not needed"))
        result = self.call(confirmed=True)
        self.assertTrue(result["ok"], result)
        self.assertNotIn("disconnect", self.effects.calls)

    def test_create_partial_or_unverified_stop_blocks_and_keeps_recovery(self):
        self.assertTrue(self.call("create", confirmed=True)["ok"])
        self.effects.installed = False
        self.assert_error(self.call(confirmed=True), "installation_incomplete")
        self.assertNotIn("stop", self.effects.calls)
        self.effects.installed = True
        self.effects.local_control = mock.Mock()
        self.assert_error(self.call(confirmed=True), "local_brain_running")
        self.assertFalse(self.saved()["stopped"])
        self.assertEqual(self.saved()["mode"], "create")

    def test_join_revokes_client_but_never_controls_remote_core(self):
        self.join()
        result = self.call(confirmed=True)
        self.assertTrue(result["ok"], result)
        self.assertEqual(self.effects.calls, ["disconnect"])
        self.assertEqual(result["result"]["previousMode"], "join")
        self.assertEqual(result["result"]["authority"], "revoked")
        self.assertIsNone(result["result"]["state"]["mode"])
        self.assertEqual(self.saved(), runtime._empty_state())
        self.assertTrue(self.call(confirmed=True)["ok"])

    def test_join_offline_retains_revocation_recovery(self):
        self.join()
        self.effects.online = False
        self.assert_error(self.call(confirmed=True), "endpoint_unreachable")
        self.assertEqual(self.effects.calls, [])
        self.assertEqual(self.saved()["mode"], "join")
        self.assertTrue(self.effects.authorized_value)
        self.effects.online = True
        self.assertTrue(self.call(confirmed=True)["ok"])

    def test_revocation_failure_preserves_connection(self):
        self.join()
        self.effects.failure = "disconnect"
        self.assert_error(self.call(confirmed=True), "operation_failed")
        self.assertEqual(self.effects.calls, ["disconnect"])
        self.assertEqual(self.saved()["mode"], "join")
        self.assertEqual(self.saved()["lastError"], "operation_failed")
        self.effects.failure = None
        self.assertTrue(self.call(confirmed=True)["ok"])

    def test_fixed_native_cli_is_json_and_never_reads_stdin(self):
        for arguments in (["--prepare-uninstall"],
                          ["--prepare-uninstall", "--state-root", str(self.root)]):
            output = io.StringIO()
            with mock.patch.object(runtime, "default_state_root", return_value=self.root):
                code = runtime.main(arguments, stdin=mock.Mock(), stdout=output, effects=self.effects)
            self.assertEqual(code, 0)
            self.assertEqual(len(output.getvalue().splitlines()), 1)
            self.assertTrue(json.loads(output.getvalue())["result"]["safeToUninstall"])
        for arguments in (["--prepare-uninstall", "--force"],
                          ["--prepare-uninstall", "--state-root", "relative"]):
            output = io.StringIO()
            self.assertEqual(runtime.main(arguments, stdout=output, effects=self.effects), 1)
            self.assertFalse(json.loads(output.getvalue())["ok"])


if __name__ == "__main__":
    unittest.main()
