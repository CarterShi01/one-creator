"""Omnigent engine, pairing, schedules and configuration."""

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

from oc_autopilot import pairing, service
from oc_autopilot.config import AGENT_KINDS, Config, Credentials, Paths, Schedule
from oc_autopilot.engine.base import GONE, IDLE, SessionSpec
from oc_autopilot.engine.omnigent import OmnigentEngine, RUNTIME_ENVIRONMENT
from oc_autopilot.oc import McpSession, OCError
from oc_autopilot.schedules import ScheduleRunner, due_slot, next_run
from oc_autopilot.state import State

from fakes import FakeLeases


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
        import oc_autopilot

        project = Path(__file__).resolve().parents[1] / "pyproject.toml"
        metadata = tomllib.loads(project.read_text(encoding="utf-8"))
        self.assertEqual(metadata["project"]["dynamic"], ["version"])
        self.assertEqual(metadata["tool"]["setuptools"]["dynamic"]["version"],
                         {"attr": "oc_autopilot.__version__"})
        self.assertEqual(oc_autopilot.__version__, "0.1.7")

    def test_round_trip_private_files_and_validation(self):
        folder = self.root / "repo"
        folder.mkdir()
        config = Config(oc_url="https://oc.example.test", machine_label="Build Box 01",
                        agents=["claude"])
        self.assertEqual(config.machine_ref, "machine://build-box-01")
        config.add_project("demo", str(folder))
        config.schedules.append(Schedule(id="nightly", project="demo", title="Nightly",
                                         daily_at="02:00"))
        config.save(self.paths)
        mode = stat.S_IMODE(os.stat(self.paths.config_file).st_mode)
        self.assertEqual(mode, 0o600)
        loaded = Config.load(self.paths)
        self.assertEqual(loaded.projects, {"demo": str(folder.resolve())})
        self.assertEqual(loaded.schedules[0].every, "daily 02:00")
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
        with self.assertRaises(ValueError):
            Schedule(id="x", project="demo", title="t", every_minutes=10, daily_at="01:00").validate()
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


class ScheduleTest(Temp):
    def test_due_slots_and_task_creation_once_per_slot(self):
        every = Schedule(id="hourly", project="demo", title="Hourly", every_minutes=60)
        daily = Schedule(id="nightly", project="demo", title="Nightly", daily_at="02:00")
        now = datetime(2026, 11, 10, 1, 30)
        self.assertIsNotNone(due_slot(every, None, now))
        self.assertIsNone(due_slot(every, datetime(2026, 11, 10, 1, 0), now))
        self.assertIsNone(due_slot(daily, None, now))
        self.assertEqual(next_run(daily, None, now), datetime(2026, 11, 10, 2, 0))
        later = datetime(2026, 11, 10, 2, 5)
        self.assertEqual(due_slot(daily, None, later), "d20261110")
        self.assertIsNone(due_slot(daily, later, datetime(2026, 11, 10, 23, 0)))
        self.assertEqual(next_run(daily, later, later), datetime(2026, 11, 11, 2, 0))

        oc = FakeLeases()
        config = Config(oc_url="https://oc", machine_label="box", projects={"demo": "/srv/demo"},
                        schedules=[every, daily])
        state = State()
        clock = {"now": later}
        runner = ScheduleRunner(config, state, oc.client("claude"), now=lambda: clock["now"])
        created = runner.tick()
        self.assertEqual({row["schedule"] for row in created}, {"hourly", "nightly"})
        arguments = oc.created[0]
        self.assertEqual((arguments["unattended"], arguments["machine"]), (True, "machine://box"))
        self.assertEqual(arguments["execution_mode"], "automatic")
        self.assertTrue(arguments["idempotency_key"].startswith("autopilot-box-"))
        self.assertEqual(runner.tick(), [])
        summary = {row["id"]: row for row in runner.summary()}
        self.assertEqual(summary["nightly"]["next_run_at"], "2026-11-11T02:00")


class ServiceTest(Temp):
    def test_systemd_install_restarts_an_already_running_runtime(self):
        calls = []

        def run(arguments):
            calls.append(arguments)
            return True, "Linger=yes"

        environment = {"XDG_CONFIG_HOME": str(self.root / "xdg")}
        with patch.dict(os.environ, environment, clear=False), \
                patch("oc_autopilot.service.sys.platform", "linux"), \
                patch("oc_autopilot.service.shutil.which", return_value="/bin/tool"), \
                patch("oc_autopilot.service._run", side_effect=run):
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
            server.routes[("POST", "/v1/account/autopilot/register")] = lambda request: (
                (401, {"error": "unauthorized"}) if request["headers"].get("Authorization") != "Bearer code-1"
                else (201, {"ok": True, "token": "oc_hand_box-autopilot", "label": "box-autopilot",
                            "principal_ref": "principal://alice", "machine_ref": request["body"]["machine_ref"]}))
            config = Config(machine_label="box")
            pairing.register(server.url, "code-1", config, self.paths)
            self.assertEqual(server.requests[0]["body"], {"machine_ref": "machine://box", "machine_label": "box"})
            loaded = Config.load(self.paths)
            self.assertEqual((loaded.oc_url, loaded.principal_ref), (server.url, "principal://alice"))
            self.assertEqual(Credentials(self.paths).machine, "oc_hand_box-autopilot")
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
            self.assertEqual(server.requests[0]["body"]["agent"], "autopilot")
            self.assertEqual(len(server.requests[0]["body"]["code_challenge"]), 43)
            self.assertEqual(pairing.PendingLink.load(self.paths).user_code, "ABCD-EFGH")
            pairing.finish(link, "wxyz-2345-6789", config, self.paths)
            exchange = server.requests[1]["body"]
            self.assertEqual(exchange["authorization_code"], "WXYZ-2345-6789")
            self.assertEqual(exchange["code_verifier"], link.verifier)
            self.assertEqual(server.requests[2]["headers"]["Authorization"], "Bearer oc_client_x")
            self.assertEqual(server.requests[2]["body"], {"label": "box-autopilot", "engine": "mcp"})
            self.assertEqual(len(server.requests), 3)
            self.assertEqual(Credentials(self.paths).machine, "oc_hand_box-autopilot")
            self.assertIsNone(pairing.PendingLink.load(self.paths))
        finally:
            server.close()


class OmnigentEngineTest(unittest.TestCase):
    def test_starts_the_loopback_server_before_registering_the_host(self):
        commands = []
        environments = []

        class Result:
            returncode = 0
            stdout = "ok"
            stderr = ""

        def run(command, **kwargs):
            commands.append(command)
            environments.append(kwargs["env"])
            return Result()

        engine = OmnigentEngine(binary="/opt/oc/omnigent", runner=run, sleep=lambda _seconds: None)
        discoveries = iter(["", "http://127.0.0.1:6767"])
        hosts = iter([False, True])
        engine._discover = lambda: next(discoveries)  # type: ignore[method-assign]
        engine._host_online = lambda _url: next(hosts)  # type: ignore[method-assign]
        engine.ensure_ready()
        self.assertEqual(commands, [
            ["/opt/oc/omnigent", "server", "--host", "127.0.0.1", "--no-open", "--background"],
            ["/opt/oc/omnigent", "start", "--server", "http://127.0.0.1:6767",
             "--non-interactive"],
        ])
        self.assertEqual(RUNTIME_ENVIRONMENT["HARNESS_CODEX_MINIMAL_CONFIG"], "1")
        self.assertTrue(all(environment["HARNESS_CODEX_MINIMAL_CONFIG"] == "1"
                            for environment in environments))
        self.assertEqual(engine.url, "http://127.0.0.1:6767")

    def test_existing_server_restarts_only_its_offline_host_on_the_exact_url(self):
        commands = []

        class Result:
            returncode = 0
            stdout = "ok"
            stderr = ""

        engine = OmnigentEngine(binary="/opt/oc/omnigent",
                                runner=lambda command, **_kwargs: commands.append(command) or Result(),
                                sleep=lambda _seconds: None)
        engine._discover = lambda: "http://127.0.0.1:45163"  # type: ignore[method-assign]
        hosts = iter([False, True])
        engine._host_online = lambda _url: next(hosts)  # type: ignore[method-assign]
        engine.ensure_ready()
        self.assertEqual(commands, [[
            "/opt/oc/omnigent", "start", "--server", "http://127.0.0.1:45163",
            "--non-interactive",
        ]])

    def test_unreachable_configured_server_fails_without_starting_a_local_one(self):
        commands = []
        engine = OmnigentEngine(url="http://127.0.0.1:6767", binary="/opt/oc/omnigent",
                                runner=lambda command, **_kwargs: commands.append(command))
        engine._healthy = lambda _url: False  # type: ignore[method-assign]
        with self.assertRaisesRegex(Exception, "已配置.*不可达"):
            engine.ensure_ready()
        self.assertEqual(commands, [])

    def test_open_send_stop_and_state_use_the_session_api(self):
        server = FakeHttp()
        try:
            server.routes[("GET", "/health")] = {"status": "ok"}
            server.routes[("GET", "/v1/agents")] = {"data": [{"id": "agent-claude", "name": "claude-native-ui"}]}
            server.routes[("GET", "/v1/hosts")] = {"hosts": [{"host_id": "h1", "online": True,
                "configured_harnesses": {"claude-native": True, "codex": "needs-auth",
                                         "kimi-native": True, "opencode-native": True,
                                         "pi-native": "binary-missing"}}]}
            server.routes[("POST", "/v1/sessions")] = {"session_id": "conv_1"}
            server.routes[("POST", "/v1/sessions/conv_1/events")] = {"ok": True}
            server.routes[("GET", "/v1/sessions/conv_1")] = {"id": "conv_1", "status": "idle",
                                                             "updated_at": 5}
            engine = OmnigentEngine(url=server.url, start=False)
            engine.ensure_ready()
            ref = engine.open(SessionSpec(agent="claude", workspace="/srv/demo", title="t",
                                          first_message="hello", mcp_url="https://oc/mcp",
                                          mcp_token="tok", labels={"oc.lease": "wl_1"},
                                          branch="legacy-branch-must-be-ignored"))
            self.assertEqual(ref, "conv_1")
            raw = next(r for r in server.requests if r["path"] == "/v1/sessions")["raw"]
            metadata = json.loads(raw.split(b"application/json\r\n\r\n", 1)[1].split(b"\r\n--", 1)[0])
            self.assertEqual((metadata["host_id"], metadata["workspace"]), ("h1", "/srv/demo"))
            self.assertEqual(metadata["labels"]["oc.lease"], "wl_1")
            self.assertNotIn("git", metadata)
            gz = raw.split(b"application/gzip\r\n\r\n", 1)[1].rsplit(b"\r\n--", 1)[0]
            with tarfile.open(fileobj=io.BytesIO(gz)) as archive:
                config = json.loads(archive.extractfile("config.yaml").read())
            self.assertEqual(config["executor"]["config"], {"harness": "claude-native",
                                                            "permission_mode": "auto"})
            self.assertEqual(config["tools"]["oc"]["headers"], {"Authorization": "Bearer tok"})
            self.assertEqual(config["tools"]["oc"]["url"], "https://oc/mcp")
            self.assertEqual(config["os_env"]["sandbox"]["env_passthrough"],
                             ["HARNESS_CODEX_MINIMAL_CONFIG"])
            events = [r["body"] for r in server.requests if r["path"].endswith("/events")]
            self.assertEqual(events[0]["data"]["content"][0]["text"], "hello")
            self.assertEqual(engine.state(ref).status, IDLE)
            engine.stop(ref)
            self.assertEqual(server.requests[-1]["body"], {"type": "stop_session"})
            self.assertEqual(engine.state("missing").status, GONE)
            report = engine.agents()
            self.assertEqual((report["claude"], report["codex"], report["pi"], report["goose"]),
                             ("ready", "needs-auth", "binary-missing", "unavailable"))
            self.assertEqual(set(report), set(AGENT_KINDS))

            def executor(agent, full):
                engine.full_access = full
                spec = SessionSpec(agent=agent, workspace="/w", title="t", first_message="m",
                                   mcp_url="https://oc/mcp", mcp_token="tok")
                with tarfile.open(fileobj=io.BytesIO(engine.bundle(spec))) as archive:
                    return json.loads(archive.extractfile("config.yaml").read())["executor"]["config"]

            self.assertEqual(executor("claude", True), {"harness": "claude-native",
                                                        "permission_mode": "bypassPermissions"})
            self.assertEqual(executor("codex", False), {
                "harness": "codex", "model": "gpt-5.6-sol", "yolo": False,
            })
            self.assertEqual(executor("kimi", True), {"harness": "kimi-native", "yolo": True})
            self.assertEqual(executor("antigravity", False), {"harness": "antigravity-native"})
            self.assertEqual(executor("opencode", True), {"harness": "opencode-native"})
            self.assertEqual(executor("copilot", False), {"harness": "copilot"})
        finally:
            server.close()

    def test_refuses_a_non_loopback_omnigent(self):
        with self.assertRaises(Exception):
            OmnigentEngine(url="https://omnigent.example.com")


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
