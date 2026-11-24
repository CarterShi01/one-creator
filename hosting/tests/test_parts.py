"""Pairing, lease client, service and configuration."""

from __future__ import annotations

import io
import json
import os
import tarfile
import stat
import tempfile
import tomllib
import threading
import unittest
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from oc_hosting import pairing, service
from oc_hosting.config import Config, Credentials, Paths
from oc_hosting.oc import LeaseClient, McpSession, OCError
from oc_hosting.state import State


class FakeHttp:
    """A loopback HTTP server whose routes the test sets."""

    def __init__(self) -> None:
        self.routes: dict[tuple[str, str], object] = {}
        self.requests: list[dict] = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _serve(self):
                length = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(length) if length else b""
                path = self.path.split("?")[0]
                is_json = "json" in (self.headers.get("Content-Type") or "")
                outer.requests.append({"method": self.command, "path": self.path,
                                       "headers": dict(self.headers), "raw": body,
                                       "body": json.loads(body) if body and is_json else None})
                route = outer.routes.get((self.command, path))
                if callable(route):
                    route = route(outer.requests[-1])
                if route is None:
                    self.send_response(404)
                    self.end_headers()
                    return
                status, value, headers = (route + ({},))[:3] if isinstance(route, tuple) else (200, route, {})
                raw = value if isinstance(value, bytes) else json.dumps(value).encode()
                self.send_response(status)
                for key, item in {"Content-Type": "application/json", **headers}.items():
                    self.send_header(key, item)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            do_GET = do_POST = _serve

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.server.shutdown()


class Temp(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.paths = Paths(self.root / "config", self.root / "state")

    def tearDown(self) -> None:
        self.tmp.cleanup()


class ConfigTest(Temp):
    def test_package_version_has_one_source_of_truth(self):
        import oc_hosting

        project = Path(__file__).resolve().parents[1] / "pyproject.toml"
        metadata = tomllib.loads(project.read_text(encoding="utf-8"))
        self.assertEqual(metadata["project"]["dynamic"], ["version"])
        self.assertEqual(metadata["tool"]["setuptools"]["dynamic"]["version"],
                         {"attr": "oc_hosting.__version__"})
        self.assertEqual(oc_hosting.__version__, "0.2.0")

    def test_round_trip_private_files_and_validation(self):
        folder = self.root / "repo"
        folder.mkdir()
        config = Config(oc_url="https://oc.example.test", machine_label="Build Box 01",
                        agents=["claude"])
        self.assertEqual(config.machine_ref, "machine://build-box-01")
        config.add_project("demo", str(folder))
        config.save(self.paths)
        mode = stat.S_IMODE(os.stat(self.paths.config_file).st_mode)
        self.assertEqual(mode, 0o600)
        loaded = Config.load(self.paths)
        self.assertEqual(loaded.projects, {"demo": str(folder.resolve())})
        self.assertEqual((loaded.confirm, loaded.autostart), ("project-files", False))
        self.assertEqual((loaded.max_task_minutes, loaded.max_tasks_per_day,
                          loaded.min_free_disk_gb), (180, 8, 5))
        with self.assertRaises(ValueError):
            config.add_project("demo", str(self.root / "missing"))
        with self.assertRaises(ValueError):
            config.add_project("bad name", str(folder))
        config.concurrency = 9
        with self.assertRaises(ValueError):
            config.validate()
        config.concurrency = 1
        config.max_tasks_per_day = 0
        with self.assertRaises(ValueError):
            config.validate()
        config.max_tasks_per_day = 8
        config.confirm = "always"
        with self.assertRaises(ValueError):
            config.validate()
        config.confirm = "never"
        config.agents = ["not-in-the-directory"]
        with self.assertRaises(ValueError):
            config.validate()
        config.agents = ["claude"]
        credentials = Credentials(self.paths)
        credentials.put("machine", "secret")
        self.assertEqual(credentials.machine, "secret")
        self.assertEqual(stat.S_IMODE(os.stat(self.paths.credentials_dir / "machine").st_mode), 0o600)
        state = State(budget_day="2026-11-12", tasks_started=3,
                      task_started_at={"wl_1": 1_794_416_400.0})
        state.save(self.paths)
        loaded_state = State.load(self.paths)
        self.assertEqual((loaded_state.budget_day, loaded_state.tasks_started),
                         ("2026-11-12", 3))
        self.assertEqual(loaded_state.task_started_at, {"wl_1": 1_794_416_400.0})


class ServiceTest(Temp):
    def test_systemd_install_restarts_an_already_running_runtime(self):
        calls = []

        def run(arguments):
            calls.append(arguments)
            return True, "Linger=yes"

        environment = {"XDG_CONFIG_HOME": str(self.root / "xdg")}
        with patch.dict(os.environ, environment, clear=False), \
                patch("oc_hosting.service.sys.platform", "linux"), \
                patch("oc_hosting.service.shutil.which", return_value="/bin/tool"), \
                patch("oc_hosting.service._run", side_effect=run):
            result = service.install(self.paths)
        self.assertIn("systemd", result)
        self.assertEqual(calls[:3], [
            ["systemctl", "--user", "daemon-reload"],
            ["systemctl", "--user", "enable", service.UNIT],
            ["systemctl", "--user", "restart", service.UNIT],
        ])


class PairingTest(Temp):
    def test_install_code_registers_this_machine_once(self):
        server = FakeHttp()
        try:
            server.routes[("POST", "/v1/account/hosting/register")] = lambda request: (
                (401, {"error": "unauthorized"}) if request["headers"].get("Authorization") != "Bearer code-1"
                else (201, {"ok": True, "token": "oc_hand_box-hosting", "label": "box-hosting",
                            "principal_ref": "principal://alice", "machine_ref": request["body"]["machine_ref"]}))
            config = Config(machine_label="box")
            pairing.register(server.url, "code-1", config, self.paths)
            self.assertEqual(server.requests[0]["body"], {"machine_ref": "machine://box", "machine_label": "box"})
            loaded = Config.load(self.paths)
            self.assertEqual((loaded.oc_url, loaded.principal_ref), (server.url, "principal://alice"))
            self.assertEqual(Credentials(self.paths).machine, "oc_hand_box-hosting")
            with self.assertRaisesRegex(RuntimeError, "安装码"):
                pairing.register(server.url, "spent", config, self.paths)
        finally:
            server.close()

    def test_device_code_fallback_issues_one_machine_credential(self):
        server = FakeHttp()
        try:
            server.routes[("POST", "/v1/account/device-authorizations")] = lambda request: (201, {
                "ok": True, "user_code": "ABCD-EFGH", "expires_in": 600,
                "machine_ref": request["body"]["machine_ref"],
                "machine_label": request["body"]["machine_label"],
                "verification_uri_complete": server.url + "/link?request=ABCD-EFGH"})
            server.routes[("POST", "/v1/account/device-authorizations/exchange")] = {
                "ok": True, "client_credential": "oc_client_x", "principal_ref": "principal://alice"}
            server.routes[("POST", "/v1/account/hands")] = lambda request: (201, {
                "token": "oc_hand_" + request["body"]["label"], "label": request["body"]["label"]})
            config = Config(oc_url=server.url, machine_label="box")
            link = pairing.start(config, self.paths)
            self.assertEqual(server.requests[0]["body"]["agent"], "hosting")
            self.assertEqual(len(server.requests[0]["body"]["code_challenge"]), 43)
            self.assertEqual(pairing.PendingLink.load(self.paths).user_code, "ABCD-EFGH")
            pairing.finish(link, "wxyz-2345-6789", config, self.paths)
            exchange = server.requests[1]["body"]
            self.assertEqual(exchange["authorization_code"], "WXYZ-2345-6789")
            self.assertEqual(exchange["code_verifier"], link.verifier)
            self.assertEqual(server.requests[2]["headers"]["Authorization"], "Bearer oc_client_x")
            self.assertEqual(server.requests[2]["body"], {"label": "box-hosting", "engine": "mcp"})
            self.assertEqual(len(server.requests), 3)
            self.assertEqual(Credentials(self.paths).machine, "oc_hand_box-hosting")
            self.assertIsNone(pairing.PendingLink.load(self.paths))
        finally:
            server.close()


class LeaseClientTest(unittest.TestCase):
    def test_registration_is_hosted_and_carries_no_retired_arguments(self):
        calls = []

        class Session:
            def invoke(self, ref, arguments):
                calls.append((ref, arguments))
                return {"ok": True}

        client = LeaseClient(Session(), "codex", machine="machine://box")
        client.register(label="box", capacity=2, version="0.2.0", projects=["demo"])
        client.ask_permission("tok", "codex 想 Run npm install", tool={"kind": "execute", "title": "Run npm install"},
                              options=["allow_once", "allow_always", "reject"])
        (register_ref, register), (ask_ref, ask) = calls
        self.assertEqual(register_ref, "work/claim/register-agent")
        self.assertEqual(register["wake"], "hosted")
        self.assertNotIn("detail", register)
        self.assertNotIn("schedules", register)
        self.assertEqual(ask_ref, "work/claim/ask-human")
        self.assertEqual((ask["kind"], ask["tool"]["kind"], ask["options"]),
                         ("permission", "execute", ["allow_once", "allow_always", "reject"]))


class ContextureResolutionTest(unittest.TestCase):
    def test_gateway_failure_is_transient_not_a_revoked_lease(self):
        server = FakeHttp()
        try:
            server.routes[("POST", "/mcp")] = (502, {"error": "bad_gateway"})
            with self.assertRaises(OCError) as caught:
                McpSession(server.url, "token").invoke("work/dispatch-status", {})
            self.assertFalse(caught.exception.reachable)

            server.routes[("POST", "/mcp")] = (400, {"error": "bad_request"})
            with self.assertRaises(OCError) as caught:
                McpSession(server.url, "token").invoke("work/dispatch-status", {})
            self.assertTrue(caught.exception.reachable)
        finally:
            server.close()

    def test_resolves_runtime_refs_and_uses_the_read_only_door(self):
        session = McpSession("https://oc.example.test", "token")
        calls = []
        role = {"name": "work", "ref": "ctx-role-work"}
        claim = {"name": "claim", "ref": "ctx-role-claim"}
        dispatch = {"name": "dispatch-status", "ref": "ctx-tool-dispatch", "read_only": True}
        register = {"name": "register-agent", "ref": "ctx-tool-register", "read_only": False}

        def call(name, arguments):
            calls.append((name, arguments))
            if name == "contexture_discover":
                return {"structuredContent": {"roles": [role]}}
            if name == "contexture_open" and arguments["ref"] == role["ref"]:
                return {"structuredContent": {"roles": [claim], "tools": [dispatch]}}
            if name == "contexture_open" and arguments["ref"] == claim["ref"]:
                return {"structuredContent": {"roles": [], "tools": [register]}}
            if name.startswith("contexture_invoke"):
                return {"structuredContent": {"ok": True}}
            raise AssertionError((name, arguments))

        session.call_tool = call  # type: ignore[method-assign]
        self.assertEqual(session.invoke("work/dispatch-status", {}), {"ok": True})
        self.assertEqual(session.invoke("work/claim/register-agent", {"agent": "codex"}), {"ok": True})
        self.assertIn(("contexture_invoke_read_only", {"ref": "ctx-tool-dispatch", "arguments": {}}), calls)
        self.assertIn(("contexture_invoke", {
            "ref": "ctx-tool-register", "arguments": {"agent": "codex"},
        }), calls)
        before = len([row for row in calls if row[0] == "contexture_discover"])
        session.invoke("work/dispatch-status", {})
        self.assertEqual(len([row for row in calls if row[0] == "contexture_discover"]), before)

    def test_rediscovers_once_when_an_oc_upgrade_retires_the_cached_ref(self):
        session = McpSession("https://oc.example.test", "token")
        calls = []
        generations = iter(("old", "new"))
        active = {"generation": "old"}

        def call(name, arguments):
            calls.append((name, arguments))
            if name == "contexture_discover":
                active["generation"] = next(generations)
                return {"structuredContent": {"roles": [
                    {"name": "work", "ref": f"ctx-role-{active['generation']}"},
                ]}}
            if name == "contexture_open":
                return {"structuredContent": {"tools": [{
                    "name": "dispatch-status",
                    "ref": f"ctx-tool-{active['generation']}",
                    "read_only": True,
                }]}}
            if name == "contexture_invoke_read_only" and arguments["ref"] == "ctx-tool-old":
                return {"isError": True, "structuredContent": {
                    "error": "stale_reference: Managed request refused",
                }}
            if name == "contexture_invoke_read_only" and arguments["ref"] == "ctx-tool-new":
                return {"structuredContent": {"ok": True}}
            raise AssertionError((name, arguments))

        session.call_tool = call  # type: ignore[method-assign]
        self.assertEqual(session.invoke("work/dispatch-status", {}), {"ok": True})
        self.assertEqual(len([row for row in calls if row[0] == "contexture_discover"]), 2)
        self.assertEqual(session._tool_refs["work/dispatch-status"][0], "ctx-tool-new")


if __name__ == "__main__":
    unittest.main()
