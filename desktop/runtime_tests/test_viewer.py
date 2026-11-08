import json
import tempfile
import unittest
from pathlib import Path

from desktop import runtime
from desktop.runtime_tests.test_runtime import EffectsDouble


class ViewerEffects:
    def __init__(self):
        self.online = True
        self.calls = []

    def probe(self, endpoint):
        self.calls.append(("probe", endpoint))
        return self.online

    def __getattr__(self, name):
        raise AssertionError("A viewer must not access Client, WSL, Host, Docker or Agent state: " + name)


class ViewerTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name).resolve(strict=True) / "viewer"
        self.effects = ViewerEffects()

    def call(self, action, **inputs):
        result = runtime.dispatch({"action": action, "input": inputs, "stateRoot": str(self.root)}, self.effects)
        self.assertTrue(result["ok"], result)
        return result["result"]

    def test_viewer_connect_and_status_only_probe_http_not_machine_authority(self):
        result = self.call("connect-view", endpoint="https://brain.example", confirmed=True)
        self.assertEqual(result["mode"], "join")
        self.assertTrue(result["viewerOnly"])
        self.assertEqual(result["authorizationScope"], "browser-session")
        self.assertEqual(result["agents"], [])
        self.assertFalse(result["execution"]["enabled"])
        self.assertEqual(self.call("status")["phase"], "ready")
        self.assertFalse(self.call("doctor")["doctor"]["localBrainRequired"])
        self.assertTrue(all(kind == "probe" for kind, _ in self.effects.calls))

    def test_offline_disconnect_and_uninstall_preserve_independent_agent_services(self):
        self.call("connect-view", endpoint="https://brain.example", confirmed=True)
        self.effects.online = False
        self.assertEqual(self.call("status")["phase"], "offline")
        self.assertIsNone(self.call("disconnect", confirmed=True)["mode"])
        self.effects.online = True
        self.call("connect-view", endpoint="https://brain.example", confirmed=True)
        self.effects.online = False
        result = self.call("prepare-uninstall", confirmed=True)
        self.assertTrue(result["safeToUninstall"])
        self.assertEqual(result["authority"], "browser-only")

    def test_legacy_execution_metadata_is_not_silently_adopted_or_discarded(self):
        self.call("status")
        saved = runtime._empty_state()
        saved.update(mode="join", endpoint="https://brain.example", phase="ready", agents=["codex"])
        runtime._write_json(self.root / "state.json", saved)
        result = runtime.dispatch({"action": "connect-view", "input": {"endpoint": "https://brain.example", "confirmed": True},
                                   "stateRoot": str(self.root)}, self.effects)
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"]["code"], "legacy_connection")
        self.assertEqual(json.loads((self.root / "state.json").read_text())["agents"], ["codex"])
        result = runtime.dispatch({"action": "disconnect-view", "input": {"confirmed": True},
                                   "stateRoot": str(self.root)}, self.effects)
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"]["code"], "legacy_connection")

    def test_viewer_state_cannot_claim_agent_execution_or_accept_credential_fields(self):
        self.call("connect-view", endpoint="https://brain.example", confirmed=True)
        for action in ["connect-agent", "enable-execution", "disable-execution"]:
            result = runtime.dispatch({"action": action, "input": {"agent": "codex"} if action == "connect-agent" else {"confirmed": True} if action == "enable-execution" else {},
                                       "stateRoot": str(self.root)}, self.effects)
            self.assertFalse(result["ok"])
            self.assertEqual(result["error"]["code"], "viewer_scope")
        state = runtime._load_state(self.root)
        state["executionEnabled"] = True
        runtime._write_json(self.root / "state.json", state)
        result = runtime.dispatch({"action": "status", "stateRoot": str(self.root)}, self.effects)
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"]["code"], "unsafe_state")
        result = runtime.dispatch({"action": "connect-view", "input": {"endpoint": "https://brain.example", "confirmed": True, "code": "secret"},
                                   "stateRoot": str(self.root)}, self.effects)
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"]["code"], "invalid_input")

    def test_new_local_brain_status_and_disconnect_do_not_inspect_independent_agent_connection(self):
        effects = EffectsDouble()
        effects.execution_metadata = lambda _endpoint: self.fail("Independent Client metadata must not be read")
        effects.execution_status = lambda _endpoint: self.fail("Independent Host must not be scanned")
        effects.check_connection = lambda _endpoint: self.fail("Existing Agent connection must not gate Brain creation")
        created = runtime.dispatch({"action": "create", "input": {"confirmed": True}, "stateRoot": str(self.root)}, effects)
        self.assertTrue(created["ok"], created)
        runtime.dispatch({"action": "stop", "stateRoot": str(self.root)}, effects)
        disconnected = runtime.dispatch({"action": "disconnect", "input": {"confirmed": True}, "stateRoot": str(self.root)}, effects)
        self.assertTrue(disconnected["ok"], disconnected)
        self.assertNotIn("disconnect", effects.calls)
        self.assertTrue((self.root / "instance" / "preserved-data").exists())
