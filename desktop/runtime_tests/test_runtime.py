from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from desktop import runtime


ROOT = Path(__file__).resolve().parents[2]


class EffectsDouble:
    """External lifecycle boundary used by focused state-machine tests."""

    def __init__(self):
        self.online = True
        self.authorized_value = False
        self.installed = False
        self.live = False
        self.owner_ready = False
        self.host = False
        self.calls = []
        self.failure = None
        self.pending = False

    def _effect(self, name):
        self.calls.append(name)
        if self.failure == name:
            raise RuntimeError("PRIVATE-TOKEN / raw command output")

    def probe(self, endpoint):
        return self.online

    def check_connection(self, endpoint):
        self._effect("check_connection")

    def authorized(self, endpoint):
        return self.authorized_value

    def execution_metadata(self, endpoint):
        return {"machineRef": "machine://test", "providerUrl": "https://provider.example"}

    def execution_status(self, endpoint):
        return {"status": "online" if self.host else "disabled", "hostOnline": self.host,
                "machineLinked": self.host, "hostId": "host-1" if self.host else None,
                "machineRef": "machine://test"}

    def enroll(self, endpoint, code=None):
        self._effect("enroll")
        if code:
            self.authorized_value = True
            self.pending = False
        if not self.authorized_value:
            self.pending = True
            return {"verificationUrl": "https://accounts.example/link?request=ABCD-EFGH",
                    "userCode": "ABCD-EFGH", "expiresAt": 2000000000}

    def pending_authorization(self, endpoint):
        if self.pending and not self.authorized_value:
            return {"verificationUrl": "https://accounts.example/link?request=ABCD-EFGH",
                    "userCode": "ABCD-EFGH", "expiresAt": 2000000000}

    def owner_continuation(self, root, endpoint):
        return None

    def begin_owner(self, root):
        return self.owner_ready

    def doctor(self, root, inputs):
        self._effect("doctor")
        return {"read_only": True, "host_ready": True, "install_ready": False,
                "failures": ["personal-release"]}

    def prepare_create(self, root, inputs):
        self._effect("prepare_create")
        return inputs

    def install(self, root, instance_id, values, staging):
        self._effect("install")
        root.mkdir()
        (root / "preserved-data").write_text("user-owned")
        self.installed = self.live = True

    def local_status(self, root):
        return {"installed": self.installed, "live": self.live, "ready": self.live,
                "ownerReady": self.owner_ready}

    def local_control(self, root, start):
        self._effect("start" if start else "stop")
        self.live = start

    def connect_agent(self, endpoint, agent):
        self._effect("connect_agent")
        return {"agent": agent, "hand": "mcp", "sessionsOwned": False}

    def set_execution(self, endpoint, enabled, **kwargs):
        self._effect("enable" if enabled else "disable")
        if not enabled and not kwargs.get("receipt"):
            runtime.fail("execution_not_owned", "No ownership receipt.")
        self.host = enabled
        return {"providerUrl": kwargs["provider_url"], "machineRef": "machine://test", "hostId": "host-1"}

    def prepare_execution(self, endpoint, provider_url, machine_ref, receipt):
        return None

    def disconnect(self, endpoint):
        self._effect("disconnect")
        self.authorized_value = False


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix=".oc-runtime-tests-", dir=ROOT)
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name) / "desktop"
        self.effects = EffectsDouble()

    def call(self, action, **inputs):
        return runtime.dispatch({"action": action, "input": inputs, "stateRoot": str(self.root)}, self.effects)

    def join(self):
        return self.call("join", confirmed=True, endpoint="https://brain.example")

    def ready_join(self):
        self.join()
        return self.call("connect-agent", agent="mcp", code="ABCD-EFGH-JKLM")

    def assert_error(self, value, code):
        self.assertEqual(value["ok"], False)
        self.assertEqual(set(value), {"ok", "error"})
        self.assertEqual(set(value["error"]), {"code", "message"})
        self.assertEqual(value["error"]["code"], code)
        self.assertNotIn("PRIVATE", json.dumps(value))

    def test_import_and_unconfigured_reads_do_not_write(self):
        for action in ("status", "doctor"):
            result = self.call(action)
            self.assertTrue(result["ok"])
            self.assertEqual(result["result"]["mode"], None)
            self.assertEqual(result["result"]["phase"], "unconfigured")
            self.assertFalse(self.root.exists())

    def test_disable_unconfigured_is_noop(self):
        self.assertTrue(self.call("disable-execution")["ok"])
        self.assertEqual(self.effects.calls, [])
        self.assertFalse((self.root / "state.json").exists())

    def test_default_product_root_is_shared_with_desktop(self):
        home = Path(self.directory.name) / "home"
        with mock.patch.object(Path, "home", return_value=home):
            self.assertEqual(runtime.default_state_root(), home / ".oc" / "product")

    def test_joined_unenabled_quit_needs_no_remote_or_wsl_inspection(self):
        self.ready_join()
        before = (self.root / "state.json").read_bytes()
        self.effects.execution_metadata = mock.Mock(side_effect=RuntimeError("must not inspect"))
        self.effects.probe = mock.Mock(side_effect=RuntimeError("must not probe"))
        result = self.call("disable-execution")
        self.assertTrue(result["ok"], result)
        self.assertTrue(result["result"]["unchanged"])
        self.assertFalse(result["result"]["execution"]["owned"])
        self.assertEqual(before, (self.root / "state.json").read_bytes())

    def test_closed_request_validation(self):
        invalid = [
            (None, "invalid_request"),
            ({"action": "shell", "input": {}}, "unknown_action"),
            ({"action": "status", "command": "secret"}, "invalid_request"),
            ({"action": "status", "input": []}, "invalid_input"),
            ({"action": "status", "input": {"endpoint": "secret"}}, "invalid_input"),
            ({"action": "status", "stateRoot": "relative"}, "invalid_path"),
            ({"action": "join", "input": {"confirmed": True, "confirm": False}}, "invalid_input"),
        ]
        for request, code in invalid:
            with self.subTest(request=request):
                self.assert_error(runtime.dispatch(request, self.effects), code)

    def test_origin_validation(self):
        for value in ("http://example.com", "https://u:secret@example.com",
                      "https://example.com/a", "https://example.com?", "https://example.com#",
                      "https://example.com?token=secret", "http://localhost.evil",
                      "http://127.0.0.1.evil", "https://example.com:0",
                      "https://example.com:99999", "https://example.com\\@evil",
                      "https://example.com/\n", "file:///local", "http://[::ffff:127.0.0.1]"):
            with self.subTest(value=value):
                self.assert_error(self.call("join", confirmed=True, endpoint=value), "invalid_endpoint")
        for value, normalized in [
            ("https://EXAMPLE.com:443/", "https://example.com"),
            ("http://127.0.0.1:8787/", "http://127.0.0.1:8787"),
            ("http://[::1]:8787", "http://[::1]:8787"),
            ("http://localhost", "http://localhost"),
        ]:
            self.assertEqual(runtime.endpoint_origin(value), normalized)

    def test_required_confirmation(self):
        for action in ("create", "join", "enable-execution", "disconnect"):
            self.assert_error(self.call(action), "confirmation_required")
        self.assertEqual(self.effects.calls, [])

    def test_join_is_pending_not_authorized_and_cannot_switch(self):
        result = self.join()["result"]
        self.assertEqual(result["phase"], "authorization-required")
        self.assertIn("verificationUrl", result["authorization"])
        self.assertEqual(result["mode"], "join")
        self.assertFalse((self.root / "instance").exists())
        self.assert_error(self.call("join", confirmed=True, endpoint="https://other.example"), "brain_conflict")
        self.assert_error(self.call("create", confirmed=True), "brain_conflict")
        self.assert_error(self.call("start"), "remote_brain")
        self.assert_error(self.call("stop"), "remote_brain")
        self.assertEqual(self.effects.calls.count("install"), 0)

    def test_code_finishes_enrollment_and_registration_has_no_session_claim(self):
        self.join()
        self.assert_error(self.call("connect-agent", agent="mcp", code="secret"), "invalid_authorization_code")
        result = self.call("connect-agent", agent="claude-code", code="ABCD-EFGH-JKLM")["result"]
        self.assertEqual(result["phase"], "ready")
        self.assertEqual(result["agent"], "claude-code")
        self.assertFalse(result["sessionsOwned"])
        self.assertEqual(result["machineRef"], "machine://test")

    def test_offline_status_and_failure_never_create_or_change_metadata(self):
        self.ready_join()
        before = (self.root / "state.json").read_bytes()
        calls = list(self.effects.calls)
        self.effects.online = False
        for _ in range(3):
            self.assertEqual(self.call("status")["result"]["phase"], "offline")
        self.assertEqual((self.root / "state.json").read_bytes(), before)
        self.assertEqual(self.effects.calls, calls)
        self.assert_error(self.call("enable-execution", confirmed=True), "endpoint_unreachable")
        self.assertNotIn("install", self.effects.calls)
        self.assertEqual(json.loads((self.root / "state.json").read_bytes())["mode"], "join")

    def test_create_idempotent_owner_pending_and_preserves_data(self):
        result = self.call("create", confirmed=True, configFile=str(self.root / "config"))["result"]
        self.assertEqual(result["mode"], "create")
        self.assertEqual(result["phase"], "authorization-required")
        self.effects.owner_ready = True
        self.assertEqual(self.call("create", confirmed=True)["result"]["phase"], "ready")
        self.assertEqual(self.effects.calls.count("install"), 1)
        self.assert_error(self.call("join", confirmed=True, endpoint="https://brain.example"), "brain_conflict")
        self.assert_error(self.call("disconnect", confirmed=True), "local_brain_running")
        self.assertEqual(self.call("stop")["result"]["phase"], "stopped")
        self.assertTrue(self.call("disconnect", confirmed=True)["ok"])
        self.assertEqual((self.root / "instance" / "preserved-data").read_text(), "user-owned")
        self.assert_error(self.call("create", confirmed=True), "instance_exists")

    def test_failed_preflight_not_configured_failed_install_not_retried(self):
        self.effects.failure = "prepare_create"
        self.assert_error(self.call("create", confirmed=True), "operation_failed")
        self.assertFalse((self.root / "state.json").exists())
        self.effects.failure = "install"
        self.assert_error(self.call("create", confirmed=True), "operation_failed")
        state = json.loads((self.root / "state.json").read_bytes())
        self.assertEqual(state["mode"], "create")
        self.assertEqual(state["phase"], "error")
        self.assertEqual(state["lastError"], "operation_failed")
        self.assert_error(self.call("create", confirmed=True), "installation_incomplete")
        self.assertEqual(self.effects.calls.count("install"), 1)

    def test_owned_execution_and_revocation_failure_keep_connection(self):
        self.ready_join()
        self.assertTrue(self.call("enable-execution", confirmed=True)["ok"])
        saved = json.loads((self.root / "state.json").read_bytes())
        self.assertTrue(saved["executionEnabled"])
        self.assertEqual(saved["executionReceipt"]["hostId"], "host-1")
        self.effects.failure = "disable"
        self.assert_error(self.call("disconnect", confirmed=True), "operation_failed")
        saved = json.loads((self.root / "state.json").read_bytes())
        self.assertEqual(saved["mode"], "join")
        self.assertTrue(saved["executionEnabled"])
        self.effects.failure = "disconnect"
        self.assert_error(self.call("disconnect", confirmed=True), "operation_failed")
        self.assertEqual(json.loads((self.root / "state.json").read_bytes())["mode"], "join")
        self.effects.failure = None
        self.assertTrue(self.call("disconnect", confirmed=True)["ok"])
        self.assertTrue(self.call("disconnect", confirmed=True)["ok"])

    def test_unowned_host_is_not_stopped_on_quit_or_disconnect(self):
        self.ready_join()
        self.effects.host = True
        self.assertTrue(self.call("disable-execution")["ok"])
        self.assertNotIn("disable", self.effects.calls)
        self.assert_error(self.call("disconnect", confirmed=True), "execution_not_owned")
        self.assertNotIn("disable", self.effects.calls)

    def test_existing_or_malformed_state_never_reset(self):
        self.root.mkdir()
        state = self.root / "state.json"
        state.write_bytes(b'{"schema":"wrong","token":"PRIVATE"}')
        os.chmod(state, 0o600)
        self.assert_error(self.call("status"), "unsafe_state")
        self.assertEqual(state.read_bytes(), b'{"schema":"wrong","token":"PRIVATE"}')

    def test_protocol_one_json_response_with_nonzero_errors(self):
        requests = [
            (b'{"action":"status"}', 0),
            (b'{"action":"status"}\n{"action":"create"}', 1),
            (b'{"action":"status","action":"create"}', 1),
            (b'{"action":"status","input":{"x":NaN}}', 1),
            (b"[]", 1), (b"\xff", 1), (b"x" * (runtime.MAX_REQUEST + 1), 1),
        ]
        for request, expected in requests:
            output = io.StringIO()
            code = runtime.main([], stdin=io.BytesIO(request), stdout=output, effects=self.effects)
            self.assertEqual(code, expected)
            self.assertEqual(len(output.getvalue().splitlines()), 1)
            self.assertEqual(json.loads(output.getvalue())["ok"], code == 0)

    def test_request_file_and_main_import_guard(self):
        request = Path(self.directory.name) / "request.json"
        runtime._private_write(request, json.dumps({"action": "status", "stateRoot": str(self.root)}).encode())
        output = io.StringIO()
        self.assertEqual(runtime.main(["--request-file", str(request)], stdout=output), 0)
        result = subprocess.run(
            [sys.executable, "-c", "import desktop.runtime; print('imported')"],
            cwd=ROOT, capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), "imported")

    def test_executable_stdin_protocol_without_system_state(self):
        executable = ROOT / "desktop" / "runtime.py"
        result = subprocess.run(
            [sys.executable, str(executable)], cwd=ROOT, input=json.dumps({
                "action": "status", "input": {}, "stateRoot": str(self.root),
            }), capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(result.returncode, 0)
        self.assertEqual(json.loads(result.stdout)["result"]["phase"], "unconfigured")
        self.assertEqual(len(result.stdout.splitlines()), 1)
        self.assertEqual(result.stderr, "")
        self.assertFalse(self.root.exists())

    def test_executable_and_client_bridge_share_runtime_classes(self):
        executable = ROOT / "desktop" / "runtime.py"
        script = """
import importlib.util,sys
path=sys.argv[1]
spec=importlib.util.spec_from_file_location("__main__",path)
module=importlib.util.module_from_spec(spec)
sys.modules["__main__"]=module
sys.argv=[path]
try: spec.loader.exec_module(module)
except SystemExit as error:
    assert error.code==0
from distribution.client import product_rpc
assert product_rpc.facade is module
assert product_rpc.ProductEffects.__mro__[1] is module.Effects
"""
        result = subprocess.run(
            [sys.executable, "-c", script, str(executable)], cwd=ROOT,
            input=json.dumps({"action": "status", "input": {}, "stateRoot": str(self.root)}),
            capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(json.loads(result.stdout)["ok"])
        self.assertFalse(self.root.exists())

    def test_packaged_metadata_adjacent_to_frozen_executable(self):
        bundle = Path(self.directory.name) / "bundle"
        bundle.mkdir()
        (bundle / "personal-release.json").write_text(json.dumps({
            "releaseUrl": "https://releases.contextoctopus.com/personal.tar",
            "unexpected": "must not propagate",
        }))
        with mock.patch.object(runtime.sys, "frozen", True, create=True), mock.patch.object(runtime.sys, "executable", str(bundle / "oc-runtime.exe")):
            values = runtime.Effects._release_inputs({})
            self.assertEqual(values, {"releaseUrl": "https://releases.contextoctopus.com/personal.tar"})
            explicit = {"releaseUrl": "https://releases.contextoctopus.com/advanced.tar"}
            self.assertEqual(runtime.Effects._release_inputs(explicit), explicit)

    def test_exception_output_and_tokens_are_suppressed(self):
        def noisy(endpoint):
            print("PRIVATE-TOKEN", file=sys.stdout)
            print("PRIVATE-TOKEN", file=sys.stderr)
            raise ValueError("PRIVATE-TOKEN")
        self.effects.check_connection = noisy
        output = io.StringIO()
        request = {"action": "join", "input": {"confirmed": True, "endpoint": "https://brain.example"},
                   "stateRoot": str(self.root)}
        code = runtime.main([], stdin=io.BytesIO(json.dumps(request).encode()), stdout=output, effects=self.effects)
        self.assertEqual(code, 1)
        self.assertNotIn("PRIVATE", output.getvalue())

    def test_bounded_subprocess_output(self):
        with self.assertRaises(runtime.FacadeError) as raised:
            runtime.bounded_run([sys.executable, "-c", "import sys; sys.stdout.write('x'*400000)"], timeout=15)
        self.assertEqual(raised.exception.code, "command_output_limit")
        result = runtime.bounded_run([sys.executable, "-c", "import sys; print(sys.stdin.read())"],
                                     input_bytes=b"safe-stdin", timeout=15)
        self.assertEqual(result.stdout.strip(), "safe-stdin")

    def test_http_rejects_redirects_and_caps_response(self):
        # Inspect the actual opener configuration without opening any socket.
        with mock.patch("urllib.request.OpenerDirector.open", side_effect=runtime.FacadeError("blocked", "blocked")) as opened:
            with self.assertRaises(runtime.FacadeError):
                runtime.Effects._http("https://brain.example", "/health/live")
            self.assertEqual(opened.call_args.kwargs["timeout"], 4)
        handler = runtime._NoRedirect()
        self.assertIsNone(handler.redirect_request(None, None, 302, None, None, "https://other.example"))
        with mock.patch("urllib.request.OpenerDirector.open") as opened:
            response = opened.return_value.__enter__.return_value
            response.status = 200
            response.read1.return_value = b"x" * 4096
            with self.assertRaises(runtime.FacadeError) as raised:
                runtime.Effects._http("https://brain.example", "/health/live")
            self.assertEqual(raised.exception.code, "invalid_response")

    def test_signed_plain_text_release_probe_checks_status_not_json(self):
        effects = runtime.Effects()
        with mock.patch("urllib.request.OpenerDirector.open") as opened:
            response = opened.return_value.__enter__.return_value
            response.status = 200
            response.read.return_value = b"ok\n"
            self.assertTrue(effects._declared_probe({
                "url": "http://127.0.0.1:8787/healthz", "statuses": [200],
            }))
            response.read.assert_not_called()
            self.assertEqual(opened.call_args.kwargs["timeout"], 4)

    def test_windows_create_missing_approved_installer_metadata_is_explicit(self):
        with mock.patch.object(runtime.sys, "platform", "win32"):
            result = runtime.dispatch({"action": "create", "input": {"confirmed": True}, "stateRoot": str(self.root)})
        self.assert_error(result, "installer_metadata_required")
        self.assertFalse((self.root / "state.json").exists())

    def test_frozen_verifier_uses_approved_bundled_hash_before_path(self):
        bundle = Path(self.directory.name) / "frozen"
        tool = bundle / "tools" / "cosign"
        tool.parent.mkdir(parents=True)
        tool.write_bytes(b"owned verifier fixture")
        import hashlib
        digest = hashlib.sha256(tool.read_bytes()).hexdigest()
        with mock.patch.object(runtime.sys, "platform", "linux"), mock.patch.object(runtime.sys, "frozen", True, create=True), mock.patch.object(runtime.sys, "executable", str(bundle / "oc-runtime")), mock.patch("shutil.which", return_value="must-not-win") as located:
            self.assertEqual(runtime.Effects._cosign({"cosignSha256": digest}), str(tool))
            located.assert_not_called()
            with self.assertRaises(runtime.FacadeError) as raised:
                runtime.Effects._cosign({"cosignSha256": "0" * 64})
            self.assertEqual(raised.exception.code, "signature_verifier_invalid")
            with self.assertRaises(runtime.FacadeError) as raised:
                runtime.Effects._cosign({})
            self.assertEqual(raised.exception.code, "signature_verifier_unapproved")

    def test_missing_execution_provider_never_guesses_brain_url(self):
        self.ready_join()
        self.effects.execution_metadata = lambda endpoint: {"machineRef": "machine://test", "providerUrl": None}
        self.assert_error(self.call("enable-execution", confirmed=True), "provider_metadata_missing")
        self.assertNotIn("enable", self.effects.calls)
        self.assertFalse(json.loads((self.root / "state.json").read_bytes())["executionEnabled"])

    def test_explicit_create_prerequisite_failure_codes(self):
        effects = runtime.Effects(client_root=Path(self.directory.name) / "private-client")
        config = Path(self.directory.name) / "config.json"
        runtime._private_write(config, b'{"schema":"contextoctopus.instance-config/1","environment":{}}')
        with mock.patch.object(runtime.sys, "platform", "linux"):
            for inputs, expected in [
                ({}, "release_required"),
                ({"releaseUrl": "https://releases.contextoctopus.com/personal.tar"}, "configuration_required"),
                ({"releaseUrl": "https://releases.contextoctopus.com/personal.tar", "configFile": str(config)}, "docker_unavailable"),
            ]:
                with mock.patch("shutil.which", return_value=None):
                    result = runtime.dispatch({"action": "create", "input": {"confirmed": True, **inputs},
                                               "stateRoot": str(self.root)}, effects)
                self.assert_error(result, expected)
                self.assertFalse((self.root / "state.json").exists())
            with mock.patch("shutil.which", side_effect=lambda name: str(config) if name == "docker" else None):
                result = runtime.dispatch({"action": "create", "input": {
                    "confirmed": True, "releaseUrl": "https://releases.contextoctopus.com/personal.tar", "configFile": str(config)},
                    "stateRoot": str(self.root)}, effects)
            self.assert_error(result, "signature_verifier_missing")
            self.assertFalse((self.root / "state.json").exists())


if __name__ == "__main__":
    unittest.main()
