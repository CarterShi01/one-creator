"""Production facade, three distinct native targets, simulated external I/O."""

from __future__ import annotations

import base64
import contextlib
import hashlib
import io
import json
import os
import subprocess
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from desktop import runtime
from desktop.runtime_tests.test_runtime import EffectsDouble, ROOT


class Response(io.BytesIO):
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


class CenterTransport:
    """Only the Account HTTP transport is simulated; Client writes are real."""

    def __init__(self):
        self.online = True
        self.starts = {}
        self.credentials = {}
        self.start_count = 0
        self.exchange_count = 0
        self.hand_count = 0
        self.revoked = set()

    def request(self, endpoint, path, *, method="GET", body=None, token=None):
        if not self.online:
            runtime.fail("endpoint_unreachable", "Simulated center unavailable.")
        if path == "/health/live":
            return 200, {"ok": True, "service": "oc-app"}
        if method == "POST" and path == "/v1/account/device-authorizations":
            self.start_count += 1
            user_code = f"ABCD-{self.start_count:04d}".replace("0", "A").replace("1", "B")
            self.starts[body["code_challenge"]] = body["machine_ref"]
            return 201, {"ok": True, "user_code": user_code, "expires_in": 600,
                         "verification_uri": "https://accounts.example/link"}
        if method == "POST" and path.endswith("/exchange"):
            verifier = body["code_verifier"]
            challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
            machine = self.starts[challenge]
            self.exchange_count += 1
            token = "PRIVATE-DEVICE-TOKEN-" + machine
            self.credentials[token] = machine
            return 200, {"ok": True, "principal_ref": "principal://owner",
                         "client_credential": token, "credential_label": machine[10:] + "-client",
                         "machine_ref": machine, "agent": "mcp"}
        if token not in self.credentials or token in self.revoked:
            return 401, {}
        if path == "/v1/account/hands" and method == "GET":
            return 200, {"ok": True, "hands": []}
        if path == "/v1/account/hands" and method == "POST":
            self.hand_count += 1
            return 201, {"ok": True, "kind": "hand", "engine": "mcp",
                         "label": body["label"], "token": "PRIVATE-HAND-TOKEN-" + body["label"]}
        if path == "/v1/hands/host-links" and method == "POST":
            return 200, {"ok": True, "link": dict(body)}
        if path.startswith("/v1/account/credentials/") and method == "DELETE":
            if "/client/" in path:
                self.revoked.add(token)
            return 200, {"ok": True}
        raise AssertionError((method, path))

    def urlopen(self, request, timeout=None):
        token = request.get_header("Authorization", "").removeprefix("Bearer ")
        body = json.loads(request.data) if request.data else None
        from urllib.parse import urlsplit
        parsed = urlsplit(request.full_url)
        try:
            status, result = self.request(parsed.scheme + "://" + parsed.netloc, parsed.path,
                                          method=request.get_method(), body=body, token=token)
        except runtime.FacadeError:
            raise urllib.error.URLError("simulated offline") from None
        if status >= 400:
            raise urllib.error.HTTPError(request.full_url, status, "", {}, None)
        response = Response(json.dumps(result).encode())
        response.status = status
        return response


class ProviderRunner:
    """Simulate only subprocess effects, including the public Host JSON shape."""

    def __init__(self, home):
        self.home = home
        self.online = False
        self.connect_count = 0
        self.stop_count = 0
        self.host_id = "host-" + home.name
        self.provider = "https://execution.example"
        self.machine = None
        self.fail_stop = False
        (home / ".local" / "bin").mkdir(parents=True)
        self.launcher = home / ".local" / "bin" / "oc"
        self.launcher.write_text("owned test launcher, never executed")
        self.binary = home / "omnigent"
        self.binary.write_text("owned test provider, never executed")
        self.binary.chmod(0o700)
        node = home / ".nvm" / "versions" / "node" / "v22.0.0" / "bin" / "node"
        node.parent.mkdir(parents=True)
        node.write_text("owned test Node prerequisite, never executed")
        node.chmod(0o700)
        client = home / ".oc" / "client"
        client.mkdir(mode=0o700, parents=True, exist_ok=True)
        runtime._write_json(
            client / "installations" / "omnigent-host" / "user.json",
            {"schema": "oc.omnigent-host-install/1", "component": "omnigent-host",
             "binary": str(self.binary), "activation": "disabled"},
        )

    def __call__(self, command, cwd=None, **options):
        self.assert_scoped(command)
        if command[0].endswith("node") and command[1:] == ["--version"]:
            return subprocess.CompletedProcess(command, 0, "v22.0.0", "")
        if command[0] == str(self.binary):
            if command[1:3] == ["host", "status"]:
                rows = ([{"server_url": self.provider, "process": "online", "host_status": "online",
                          "host_id": self.host_id}] if self.online else [])
                return subprocess.CompletedProcess(command, 0, json.dumps({"daemons": rows}), "")
            if command[1:3] == ["host", "enable"]:
                self.connect_count += 1
                self.provider = command[command.index("--server") + 1]
                self.machine = (self.home / ".oc" / "client" / "machine-ref").read_text().strip()
                self.online = True
            elif command[1:3] == ["host", "stop"]:
                self.stop_count += 1
                if self.fail_stop:
                    return subprocess.CompletedProcess(command, 1, "PRIVATE RAW ERROR", "")
                self.online = False
            elif command[1:3] != ["host", "disable"]:
                raise AssertionError(command)
            return subprocess.CompletedProcess(command, 0, "", "")
        args = command[2:]
        if args[:2] == ["omnigent", "connect"]:
            self.connect_count += 1
            self.provider = args[args.index("--server") + 1]
            self.machine = args[args.index("--machine") + 1]
            self.online = True
            runtime._write_json(
                self.home / ".oc" / "client" / "installations" / "omnigent-host" / "user.json",
                {"schema": "oc.managed-unit/1", "component": "omnigent-host", "binary": str(self.binary),
                 "link_state": "linked", "machine_ref": self.machine},
            )
        elif args[:2] == ["omnigent", "stop"]:
            self.stop_count += 1
            if self.fail_stop:
                return subprocess.CompletedProcess(command, 1, "PRIVATE RAW ERROR", "")
            self.online = False
        else:
            raise AssertionError(command)
        return subprocess.CompletedProcess(command, 0, "human success is not authorization", "")

    @staticmethod
    def assert_scoped(command):
        if "--force" in command or "prune" in command or "kill" in command:
            raise AssertionError("broad or forced command")


class MachineGridTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix=".oc-grid-tests-", dir=ROOT)
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.network = CenterTransport()
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        # A Windows host cannot enforce POSIX modes/locks. Simulate only those
        # external filesystem primitives; the actual Client protocol and store
        # operations below still execute unchanged.
        self.stack.enter_context(mock.patch.object(runtime.sys, "platform", "linux"))
        self.stack.enter_context(mock.patch("distribution.client.state.layout.credential_lock",
                                            side_effect=lambda layout: contextlib.nullcontext()))
        if os.name == "nt":
            self.stack.enter_context(mock.patch("distribution.client.connection._private_value",
                                                side_effect=lambda p: runtime._private_read(p).decode().strip()))
            self.stack.enter_context(mock.patch("distribution.client.mcp_registration._read",
                                                side_effect=lambda p: json.loads(runtime._private_read(p))))
    def grid(self, machines, consumers):
        # Only the center's external Docker/first-owner boundary is doubled;
        # all machines execute production Client and Host lifecycle code.
        center = EffectsDouble()
        center.owner_ready = True
        center_root = self.root / "center"
        center_home = self.root / "center-home"
        center_provider = ProviderRunner(center_home)
        center_effects = runtime.Effects(client_root=center_home / ".oc" / "client",
                                         run=center_provider, http=self.network.request)
        for name in ("prepare_create", "install", "local_status", "local_control", "owner_continuation", "begin_owner"):
            setattr(center_effects, name, getattr(center, name))
        def center_call(action, inputs=None):
            with mock.patch.object(Path, "home", return_value=center_home), mock.patch("shutil.which", return_value=None):
                return runtime.dispatch({"action": action, "input": inputs or {}, "stateRoot": str(center_root)}, center_effects)
        created = center_call("create", {"confirmed": True})
        self.assertTrue(created["ok"], created)
        self.assertEqual(center.calls.count("install"), 1)
        self.assertIn("authorization", center_call("connect-agent", {"agent": "mcp"})["result"])
        self.assertTrue(center_call("connect-agent", {"agent": "mcp", "code": "ABCD-EFGH-JKLM"})["ok"])
        runtime._write_json(center_effects.client_root / "components" / "omnigent-host" / "config.json",
                            {"schema": "oc.omnigent-host-config/1", "server_url": center_provider.provider})
        self.assertTrue(center_call("enable-execution", {"confirmed": True})["ok"])
        center_targets = set()
        for target in ("claude-code", "codex", "mcp"):
            result = center_call("connect-agent", {"agent": target})
            self.assertTrue(result["ok"], result)
            center_targets.add(result["result"]["target"])
            self.assertEqual(center_provider.connect_count, 1)
        self.assertEqual(center_targets, {"claude-code", "codex", "mcp"})
        workers = []
        for index in range(machines - 1):
            home = self.root / f"worker-{index}"
            provider = ProviderRunner(home)
            effects = runtime.Effects(client_root=home / ".oc" / "client",
                                      run=provider, http=self.network.request)
            state_root = home / "desktop"

            def invoke(action, inputs=None, *, effects=effects, home=home, root=state_root):
                with mock.patch.object(Path, "home", return_value=home), mock.patch("shutil.which", return_value=None):
                    return runtime.dispatch({"action": action, "input": inputs or {}, "stateRoot": str(root)}, effects)

            pending = invoke("join", {"confirmed": True, "endpoint": "https://brain.example"})
            self.assertTrue(pending["ok"], pending)
            self.assertEqual(pending["result"]["phase"], "authorization-required")
            self.assertFalse((state_root / "instance").exists())
            machine_before = (effects.client_root / "machine-ref").read_bytes()
            self.assertTrue(invoke("join", {"confirmed": True, "endpoint": "https://brain.example"})["ok"])
            ready = invoke("connect-agent", {"agent": "mcp", "code": "ABCD-EFGH-JKLM"})
            self.assertTrue(ready["ok"], ready)
            self.assertEqual(ready["result"]["phase"], "ready")
            runtime._write_json(effects.client_root / "components" / "omnigent-host" / "config.json",
                                {"schema": "oc.omnigent-host-config/1", "server_url": provider.provider})
            self.assertTrue(invoke("enable-execution", {"confirmed": True})["ok"])
            enrollment_count, exchange_count = self.network.start_count, self.network.exchange_count
            registered_targets = set()
            labels = ("claude-code", "codex", "mcp")
            for consumer in range(consumers):
                value = invoke("connect-agent", {"confirmed": True, "agent": labels[consumer % len(labels)]})
                self.assertTrue(value["ok"], value)
                self.assertEqual(value["result"]["hand"], "mcp")
                self.assertEqual(value["result"]["registrationState"], "registered")
                self.assertFalse(value["result"]["sessionsOwned"])
                registered_targets.add(value["result"]["target"])
                self.assertEqual(self.network.start_count, enrollment_count)
                self.assertEqual(self.network.exchange_count, exchange_count)
                self.assertEqual(provider.connect_count, 1)
            self.assertEqual(registered_targets, {"claude-code", "codex", "mcp"})
            self.assertTrue((home / ".claude.json").is_file())
            self.assertTrue((home / ".codex" / "config.toml").is_file())
            for _ in range(3):
                enabled = invoke("enable-execution", {"confirmed": True})
                self.assertTrue(enabled["ok"], enabled)
                self.assertTrue(enabled["result"]["execution"]["owned"])
            self.assertEqual(provider.connect_count, 1)
            self.assertEqual(machine_before, (effects.client_root / "machine-ref").read_bytes())
            self.assertEqual(invoke("stop")["error"]["code"], "remote_brain")
            self.assertEqual(invoke("create", {"confirmed": True})["error"]["code"], "brain_conflict")
            workers.append((invoke, state_root, effects, provider))
        self.assertEqual(self.network.start_count, machines)
        self.assertEqual(self.network.exchange_count, machines)
        self.assertEqual(self.network.hand_count, machines)
        first_call, first_root, first_effects, _ = workers[0]
        before = (first_root / "state.json").read_bytes()
        def disconnected_worker(*args, **kwargs):
            runtime.fail("endpoint_unreachable", "Only this worker is isolated.")
        first_effects.http = disconnected_worker
        self.assertEqual(first_call("status")["result"]["phase"], "offline")
        self.assertEqual(before, (first_root / "state.json").read_bytes())
        for invoke, _, _, _ in workers[1:]:
            self.assertEqual(invoke("status")["result"]["phase"], "ready")
        first_effects.http = self.network.request
        self.network.online = False
        metadata = {str(root): (root / "state.json").read_bytes() for _, root, _, _ in workers}
        identities = [p.host_id for _, _, _, p in workers]
        for invoke, root, effects, provider in workers:
            for _ in range(3):
                value = invoke("status")
                self.assertTrue(value["ok"], value)
                self.assertEqual(value["result"]["phase"], "offline")
                self.assertEqual((root / "state.json").read_bytes(), metadata[str(root)])
                self.assertFalse((root / "instance").exists())
            self.assertFalse(invoke("join", {"confirmed": True, "endpoint": "https://brain.example"})["ok"])
            self.assertEqual(provider.connect_count, 1)
        self.assertEqual(identities, [p.host_id for _, _, _, p in workers])
        self.network.online = True
        # Stop/revoke failures retain the connection and cannot affect peers.
        first, root, effects, provider = workers[0]
        provider.fail_stop = True
        failed = first("disconnect", {"confirmed": True})
        self.assertFalse(failed["ok"])
        self.assertEqual(json.loads((root / "state.json").read_bytes())["mode"], "join")
        self.assertNotIn("PRIVATE", json.dumps(failed))
        provider.fail_stop = False
        self.assertTrue(first("disconnect", {"confirmed": True})["ok"])
        self.assertEqual(first("status")["result"]["phase"], "unconfigured")
        for invoke, root, effects, provider in workers[1:]:
            self.assertEqual(provider.stop_count, 0)
            self.assertEqual(invoke("join", {"confirmed": True, "endpoint": "https://brain.example"})["result"]["phase"], "ready")
            self.assertTrue(provider.online)
        self.assertEqual(center.calls.count("install"), 1)
        self.assertEqual(center_provider.stop_count, 0)
        self.assertTrue(center_call("connect-agent", {"agent": "mcp"})["ok"])
        self.assertTrue((center_root / "instance" / "preserved-data").exists())

    def test_five_machines_three_distinct_targets(self):
        self.grid(5, 3)

    def test_twelve_machines_three_distinct_targets(self):
        self.grid(12, 3)

    def test_unknown_exchange_outcome_never_reenrolls(self):
        home = self.root / "uncertain-exchange"
        provider = ProviderRunner(home)
        effects = runtime.Effects(client_root=home / ".oc" / "client",
                                  run=provider, http=self.network.request)
        state = home / "desktop"
        def invoke(action, inputs):
            with mock.patch.object(Path, "home", return_value=home), mock.patch("shutil.which", return_value=None):
                return runtime.dispatch({"action": action, "input": inputs, "stateRoot": str(state)}, effects)
        self.assertTrue(invoke("join", {"confirmed": True, "endpoint": "https://brain.example"})["ok"])
        original = self.network.request
        def lost_reply(endpoint, path, **kwargs):
            value = original(endpoint, path, **kwargs)
            if path.endswith("/exchange"):
                runtime.fail("endpoint_unreachable", "Response lost after server committed.")
            return value
        effects.http = lost_reply
        self.assertFalse(invoke("connect-agent", {"agent": "mcp", "code": "ABCD-EFGH-JKLM"})["ok"])
        effects.http = original
        for _ in range(2):
            result = invoke("connect-agent", {"agent": "mcp", "code": "ABCD-EFGH-JKLM"})
            self.assertEqual(result["error"]["code"], "enrollment_incomplete")
        self.assertEqual(self.network.exchange_count, 1)
        self.assertEqual(self.network.start_count, 1)
        result = invoke("disconnect", {"confirmed": True})
        self.assertEqual(result["error"]["code"], "enrollment_incomplete")
        self.assertEqual(json.loads((state / "state.json").read_bytes())["mode"], "join")


if __name__ == "__main__":
    unittest.main()
