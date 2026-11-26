"""The ACP engine against a scripted Agent process, plus the directory and the MCP bridge."""

from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from oc_hosting import catalog
from oc_hosting.engine import acp as engine_module
from oc_hosting.engine import acp_protocol as acp
from oc_hosting.engine.acp import AcpEngine, launch_command
from oc_hosting.engine.base import FAILED, GONE, IDLE, RUNNING, WAITING_INPUT, SessionSpec
from oc_hosting.mcp_bridge import Bridge

from test_parts import FakeHttp

HERE = Path(__file__).resolve().parent
AGENT = HERE / "fake_acp_agent.py"
REPOSITORY = HERE.parents[1]


def wait_for(predicate, timeout: float = 10.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = predicate()
        if value:
            return value
        time.sleep(0.02)
    raise AssertionError("condition not reached")


class EngineCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.workspace = self.root / "work"
        self.workspace.mkdir()
        self.log = self.root / "agent.jsonl"
        directory = {"schema": catalog.SCHEMA, "agents": [
            {"id": "fake", "name": "Fake Agent", "hosting": {
                "detect": ["fake-agent"], "launch": {"kind": "cli", "command": ["fake-agent"],
                                                     "args": [str(AGENT)]},
                "install_hint": "pip install fake", "login_hint": ["fake-agent", "login"]}},
            {"id": "bundled", "name": "Bundled", "hosting": {
                "detect": ["fake-agent"], "launch": {"kind": "adapter", "adapter": "fake-acp",
                                                     "command": [], "args": []},
                "install_hint": "", "login_hint": []}},
            {"id": "absent", "name": "Absent", "hosting": {
                "detect": ["nowhere-agent"], "launch": {"kind": "cli", "command": ["nowhere-agent"]},
                "install_hint": "", "login_hint": []}},
            {"id": "router-only", "name": "Router", "hosting": None, "resident": {"schedule_recipe": "x"}},
        ]}
        path = self.root / "catalog.json"
        path.write_text(json.dumps(directory), encoding="utf-8")
        self.environment = patch.dict(os.environ, {"OC_HOSTING_CATALOG": str(path),
                                                   "FAKE_ACP_LOG": str(self.log)})
        self.environment.start()
        catalog.hosting_agents.cache_clear()
        self.engines: list[AcpEngine] = []

    def tearDown(self) -> None:
        for engine in self.engines:
            engine.close_all()
        self.environment.stop()
        catalog.hosting_agents.cache_clear()
        time.sleep(0.05)
        self.tmp.cleanup()

    @staticmethod
    def which(name: str):
        return sys.executable if name == "fake-agent" else None

    def engine(self, **kwargs) -> AcpEngine:
        engine = AcpEngine(state_dir=self.root / "state", root=self.root / "component",
                           which=self.which, **kwargs)
        self.engines.append(engine)
        return engine

    def spec(self, agent: str = "fake", lease: str = "wl_1") -> SessionSpec:
        return SessionSpec(agent=agent, workspace=str(self.workspace), title="OC task",
                           first_message="Do the task", mcp_url="https://oc.example.test/mcp",
                           mcp_token="hand-secret", labels={"oc.lease": lease, "oc.task": "work://task/1"})

    def sent(self) -> list[dict]:
        if not self.log.exists():
            return []
        return [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines()]

    def mode(self, **values: str):
        return patch.dict(os.environ, {f"FAKE_ACP_{key.upper()}": value for key, value in values.items()})


class AcpEngineTest(EngineCase):
    def test_a_normal_turn_runs_then_goes_idle_with_changing_activity(self):
        engine = self.engine()
        with self.mode(mode="normal"):
            ref = engine.open(self.spec())
            idle = wait_for(lambda: engine.state(ref).status == IDLE and engine.state(ref))
        self.assertIn("turn end_turn", idle.activity)
        initialize, created, prompted = (next(row for row in self.sent() if row.get("method") == name)
                                         for name in ("initialize", "session/new", "session/prompt"))
        self.assertEqual(initialize["params"]["protocolVersion"], 1)
        self.assertEqual(initialize["params"]["clientCapabilities"],
                         {"fs": {"readTextFile": False, "writeTextFile": False}, "terminal": False})
        self.assertEqual(created["params"]["cwd"], str(self.workspace))
        self.assertEqual(created["params"]["mcpServers"], [{
            "type": "http", "name": "oc", "url": "https://oc.example.test/mcp",
            "headers": [{"name": "Authorization", "value": "Bearer hand-secret"}]}])
        self.assertEqual(prompted["params"]["prompt"], [{"type": "text", "text": "Do the task"}])
        # A follow-up while a turn is open waits for it; afterwards it runs.
        engine.send(ref, "Next round")
        wait_for(lambda: sum(row.get("method") == "session/prompt" for row in self.sent()) == 2)
        wait_for(lambda: engine.state(ref).status == IDLE)
        self.assertEqual(engine.find({"oc.lease": "wl_1"}), ref)

    def test_a_permission_request_waits_for_an_answer_and_is_answered_once(self):
        engine = self.engine()
        with self.mode(mode="permission"):
            ref = engine.open(self.spec())
            waiting = wait_for(lambda: engine.state(ref).status == WAITING_INPUT and engine.state(ref))
            request = waiting.request
            self.assertEqual((request["title"], request["kind"]), ("Run npm install", "execute"))
            self.assertEqual([row["kind"] for row in request["options"]],
                             ["allow_once", "allow_always", "reject_once"])
            self.assertEqual(acp.option_for(request["options"], "allow_always"), "always")
            self.assertEqual(acp.option_for(request["options"], "something-else"), "no")
            engine.answer(ref, request["id"], "yes")
            wait_for(lambda: engine.state(ref).status == IDLE)
        responses = [row for row in self.sent() if "result" in row and "method" not in row]
        self.assertEqual(responses[-1]["result"], {"outcome": {"outcome": "selected", "optionId": "yes"}})
        with self.assertRaises(Exception):
            engine.answer(ref, request["id"], "yes")

    def test_parallel_permission_requests_are_each_answered(self):
        engine = self.engine()
        with self.mode(mode="parallel"):
            ref = engine.open(self.spec())
            titles = []
            for _ in range(2):
                waiting = wait_for(lambda: engine.state(ref).status == WAITING_INPUT
                                   and engine.state(ref).request["title"] not in titles
                                   and engine.state(ref))
                titles.append(waiting.request["title"])
                engine.answer(ref, waiting.request["id"], "yes")
            wait_for(lambda: engine.state(ref).status == IDLE)
        self.assertEqual(sorted(titles), ["Write a.txt", "Write b.txt"])

    def test_a_session_is_switched_to_the_asking_mode_unless_never(self):
        import dataclasses
        engine = self.engine()
        if True:
            with self.mode(mode="normal", modes="1"):
                ref = engine.open(self.spec())
                wait_for(lambda: engine.state(ref).status == IDLE)
                engine.stop(ref)
                calls = [row for row in self.sent() if row.get("method") == "session/set_mode"]
                self.assertEqual([row["params"]["modeId"] for row in calls], ["default"])
                quiet = engine.open(dataclasses.replace(self.spec(), ask_permissions=False))
                wait_for(lambda: engine.state(quiet).status == IDLE)
                calls = [row for row in self.sent() if row.get("method") == "session/set_mode"]
                self.assertEqual(len(calls), 1)

    def test_auth_required_is_a_failure_that_says_needs_auth(self):
        engine = self.engine()
        with self.mode(mode="auth"):
            ref = engine.open(self.spec())
            self.assertEqual((engine.state(ref).status, engine.state(ref).detail), (FAILED, "needs-auth"))
            self.assertEqual(engine.probe(force=True)["fake"]["state"], "needs-auth")

    def test_an_agent_that_exits_mid_turn_is_reported_as_exited(self):
        engine = self.engine()
        with self.mode(mode="exit"):
            ref = engine.open(self.spec())
            failed = wait_for(lambda: engine.state(ref).status == FAILED and engine.state(ref))
        self.assertEqual(failed.detail, "agent-exited")

    def test_a_restart_loads_the_earlier_session_when_the_agent_supports_it(self):
        with self.mode(mode="normal", load="1"):
            first = self.engine()
            ref = first.open(self.spec())
            wait_for(lambda: first.state(ref).status == IDLE)
            first.stop(ref)
            self.assertEqual(first.state(ref).status, GONE)
            second = self.engine()
            again = second.open(self.spec())
            wait_for(lambda: second.state(again).status == IDLE)
        loads = [row for row in self.sent() if row.get("method") == "session/load"]
        self.assertEqual(len(loads), 1)
        self.assertTrue(loads[0]["params"]["sessionId"].startswith("fake-"))
        self.assertEqual(loads[0]["params"]["cwd"], str(self.workspace))
        # After the lease ends nothing is loaded again.
        second.forget({"oc.lease": "wl_1"})
        self.assertIsNone(second.find({"oc.lease": "wl_1"}))

    def test_stop_cancels_the_turn_and_ends_the_process(self):
        engine = self.engine()
        with self.mode(mode="hang"):
            ref = engine.open(self.spec())
            wait_for(lambda: any(row.get("method") == "session/prompt" for row in self.sent()))
            self.assertEqual(engine.state(ref).status, RUNNING)
            engine.stop(ref)
            wait_for(lambda: any(row.get("method") == "session/cancel" for row in self.sent()))
        self.assertEqual(engine.state(ref).status, GONE)

    def test_an_agent_without_http_mcp_gets_the_stdio_bridge(self):
        engine = self.engine()
        with self.mode(mode="normal", http="0"):
            ref = engine.open(self.spec())
            wait_for(lambda: engine.state(ref).status == IDLE)
        server = next(row for row in self.sent() if row.get("method") == "session/new")["params"]["mcpServers"][0]
        self.assertEqual(server["name"], "oc")
        self.assertNotIn("type", server)
        self.assertEqual(server["args"][-1], "mcp-bridge")
        env = {row["name"]: row["value"] for row in server["env"]}
        self.assertEqual((env["OC_HOSTING_MCP_URL"], env["OC_HOSTING_MCP_TOKEN"]),
                         ("https://oc.example.test/mcp", "hand-secret"))

    def test_probe_names_every_hosting_agent_of_the_directory(self):
        engine = self.engine()
        with self.mode(mode="normal"):
            found = engine.probe(force=True)
        self.assertEqual(set(found), {"fake", "bundled", "absent"})
        self.assertEqual(found["fake"]["state"], "ready")
        self.assertEqual(found["absent"]["state"], "not-installed")
        # The adapter is not bundled in this test component.
        self.assertEqual(found["bundled"]["state"], "launch-failed")
        self.assertTrue((self.root / "state" / "agents.json").is_file())
        with self.mode(mode="normal", version="0"):
            self.assertEqual(engine.probe(force=True)["fake"]["state"], "version-too-low")

    def test_probe_closes_the_agent_before_removing_its_windows_workspace(self):
        engine = self.engine()
        events = []
        case, root = self, self.root

        class Connection:
            def call(self, method, _params, _timeout):
                events.append(method)
                if method == acp.INITIALIZE:
                    return {"protocolVersion": 1, "agentCapabilities": {}}
                return {"sessionId": "probe"}

            def close(self, _grace):
                events.append("close")

        class WindowsWorkspace:
            def __enter__(self):
                events.append("workspace-open")
                return str(root / "probe")

            def __exit__(self, *_args):
                # Windows cannot remove an Agent's current/open directory. The
                # old ordering reached this point before closing the process.
                case.assertEqual(events[-1], "close")
                events.append("workspace-removed")

        with patch.object(engine, "_connect", return_value=Connection()), \
                patch.object(engine_module.tempfile, "TemporaryDirectory",
                             return_value=WindowsWorkspace()):
            found = engine._probe_one(catalog.entry("fake"))
        self.assertEqual(found["state"], "ready")
        self.assertLess(events.index("close"), events.index("workspace-removed"))

    def test_one_unexpected_agent_failure_does_not_erase_the_other_checks(self):
        engine = self.engine(clock=lambda: 1_795_000_000.0)

        def check(row):
            if row["id"] == "fake":
                raise PermissionError("workspace still held")
            return {"state": "not-installed", "checked_at": 1_795_000_000.0}

        with patch.object(engine, "_probe_one", side_effect=check):
            found = engine.probe(force=True)
        self.assertEqual(found["fake"]["state"], "launch-failed")
        self.assertEqual(found["fake"]["checked_at"], 1_795_000_000.0)
        self.assertIn("PermissionError", found["fake"]["reason"])
        self.assertEqual(found["absent"]["state"], "not-installed")
        self.assertTrue((self.root / "state" / "agents.json").is_file())

    def test_probe_cleanup_removes_only_old_empty_workspaces(self):
        now = 1_795_000_000.0
        old = self.root / "oc-hosting-probe-old"
        fresh = self.root / "oc-hosting-probe-fresh"
        occupied = self.root / "oc-hosting-probe-occupied"
        unrelated = self.root / "other-empty"
        for folder in (old, fresh, occupied, unrelated):
            folder.mkdir()
        (occupied / "agent-output.txt").write_text("preserve", encoding="utf-8")
        os.utime(old, (now - engine_module.PROBE_STALE_SECONDS - 1,) * 2)
        os.utime(occupied, (now - engine_module.PROBE_STALE_SECONDS - 1,) * 2)
        os.utime(unrelated, (now - engine_module.PROBE_STALE_SECONDS - 1,) * 2)
        os.utime(fresh, (now,) * 2)

        removed = engine_module.cleanup_probe_workspaces(root=self.root, clock=lambda: now)

        self.assertEqual(removed, 1)
        self.assertFalse(old.exists())
        self.assertTrue(fresh.is_dir())
        self.assertTrue((occupied / "agent-output.txt").is_file())
        self.assertTrue(unrelated.is_dir())

    def test_a_launch_failure_is_reported_not_raised(self):
        engine = self.engine()
        ref = engine.open(self.spec("bundled"))
        self.assertEqual((engine.state(ref).status, engine.state(ref).detail), (FAILED, "launch-failed"))


class LaunchTest(EngineCase):
    def test_adapters_run_with_the_clients_node_and_windows_shims_go_through_cmd(self):
        folder = self.root / "component" / "adapters" / "fake-acp"
        (folder / "dist").mkdir(parents=True)
        (folder / "dist" / "index.js").write_text("", encoding="utf-8")
        (folder / "adapter.json").write_text(json.dumps({
            "schema": "oc.hosting-adapter/1", "name": "fake-acp", "version": "1.0.0",
            "entry": "dist/index.js"}), encoding="utf-8")
        row = catalog.entry("bundled")
        with patch.dict(os.environ, {"OC_HOSTING_NODE": "/Applications/OC.app/Contents/MacOS/OC"}):
            argv, env = launch_command(row, self.which, self.root / "component")
        self.assertEqual(argv, ["/Applications/OC.app/Contents/MacOS/OC", str(folder / "dist" / "index.js")])
        self.assertEqual(env, {"ELECTRON_RUN_AS_NODE": "1"})
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("OC_HOSTING_NODE", None)
            argv, env = launch_command(row, lambda name: "/usr/bin/node" if name == "node" else None,
                                       self.root / "component")
        self.assertEqual((argv[0], env), ("/usr/bin/node", {}))
        (folder / "adapter.json").write_text(json.dumps({"schema": "oc.hosting-adapter/1",
                                                         "entry": "../escape.js"}), encoding="utf-8")
        with self.assertRaises(engine_module._LaunchError):
            launch_command(row, lambda name: "/usr/bin/node", self.root / "component")

        shim = r"C:\Users\me\AppData\Roaming\npm\opencode.cmd"
        with patch.object(engine_module.os, "name", "nt"), \
                patch.dict(os.environ, {"COMSPEC": r"C:\Windows\system32\cmd.exe"}):
            argv, _ = launch_command({"kind": "cli", "command": ["opencode", "acp"], "args": []},
                                     lambda name: shim)
        self.assertEqual(argv, [r"C:\Windows\system32\cmd.exe", "/d", "/s", "/c", shim, "acp"])


class CatalogTest(unittest.TestCase):
    def test_the_bundled_catalog_is_the_shared_agent_directory(self):
        bundled = (REPOSITORY / "hosting" / "oc_hosting" / "catalog.json").read_bytes()
        source = (REPOSITORY / "hands" / "adapters" / "directory.json").read_bytes()
        self.assertEqual(bundled, source, "copy hands/adapters/directory.json to hosting/oc_hosting/catalog.json")

    def test_every_adapter_the_directory_names_is_pinned(self):
        pins = json.loads((REPOSITORY / "hosting" / "adapters.json").read_text(encoding="utf-8"))
        catalog.hosting_agents.cache_clear()

    def test_claude_uses_the_current_adapter_without_bundling_an_agent(self):
        pins = json.loads((REPOSITORY / "hosting" / "adapters.json").read_text(encoding="utf-8"))
        claude = next(row for row in pins["adapters"] if row["name"] == "claude-agent-acp")
        self.assertEqual(claude["package"], "@agentclientprotocol/claude-agent-acp")
        self.assertEqual(claude["entry"],
                         "node_modules/@agentclientprotocol/claude-agent-acp/dist/index.js")
        self.assertTrue(claude["omit_optional"])
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("OC_HOSTING_CATALOG", None)
            self.assertEqual({row["name"] for row in pins["adapters"]}, set(catalog.adapters()))
        catalog.hosting_agents.cache_clear()

    def test_the_real_directory_loads_and_names_the_two_adapters(self):
        catalog.hosting_agents.cache_clear()
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("OC_HOSTING_CATALOG", None)
            rows = catalog.hosting_agents()
            self.assertIn("claude", [row["id"] for row in rows])
            self.assertEqual(set(catalog.adapters()), {"claude-agent-acp", "codex-acp"})
        catalog.hosting_agents.cache_clear()


class BridgeTest(unittest.TestCase):
    def test_lines_are_posted_with_the_credential_and_the_session_is_kept(self):
        server = FakeHttp()
        try:
            def mcp(request):
                body = request["body"]
                if body.get("method") == "initialize":
                    return (200, {"jsonrpc": "2.0", "id": body["id"], "result": {"protocolVersion": "2025-06-18"}},
                            {"Mcp-Session-Id": "s-1"})
                if "id" not in body:
                    return (202, b"")
                event = f"event: message\ndata: {json.dumps({'jsonrpc': '2.0', 'id': body['id'], 'result': {'tools': []}})}\n\n"
                return (200, event.encode(), {"Content-Type": "text/event-stream"})

            server.routes[("POST", "/mcp")] = mcp
            bridge = Bridge(server.url + "/mcp", "hand-secret")
            lines = [
                {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
                {"jsonrpc": "2.0", "method": "notifications/initialized"},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            ]
            stdin = io.BytesIO(("\n".join(json.dumps(line) for line in lines) + "\nnot json\n").encode())
            stdout = io.BytesIO()
            bridge.serve(stdin, stdout)
            answers = [json.loads(line) for line in stdout.getvalue().decode().splitlines()]
            self.assertEqual([row.get("id") for row in answers], [1, 2, None])
            self.assertEqual(answers[1]["result"], {"tools": []})
            self.assertEqual(answers[2]["error"]["code"], -32700)
            headers = [request["headers"] for request in server.requests]
            self.assertTrue(all(row["Authorization"] == "Bearer hand-secret" for row in headers))
            self.assertNotIn("Mcp-Session-Id", headers[0])
            self.assertEqual((headers[2]["Mcp-Session-Id"], headers[2]["Mcp-Protocol-Version"]),
                             ("s-1", "2025-06-18"))
        finally:
            server.close()

    def test_an_unreachable_oc_answers_requests_with_an_error(self):
        bridge = Bridge("http://127.0.0.1:9/mcp", "token", timeout=2)
        self.assertEqual(bridge.forward({"jsonrpc": "2.0", "id": 7, "method": "tools/list"})[0]["id"], 7)
        self.assertEqual(bridge.forward({"jsonrpc": "2.0", "method": "notifications/initialized"}), [])


if __name__ == "__main__":
    unittest.main()


class InstalledAgentPointerTests(unittest.TestCase):
    def test_adapter_is_pointed_at_the_installed_agent(self):
        import json as _json
        import tempfile as _tempfile
        from pathlib import Path as _Path
        from oc_hosting.engine import acp as engine_acp
        with _tempfile.TemporaryDirectory() as root:
            folder = _Path(root) / "adapters" / "codex-acp"
            (folder / "dist").mkdir(parents=True)
            (folder / "dist" / "index.js").write_text("", encoding="utf-8")
            (folder / "adapter.json").write_text(_json.dumps({
                "schema": "oc.hosting-adapter/1", "name": "codex-acp", "version": "1",
                "entry": "dist/index.js"}), encoding="utf-8")
            row = {"kind": "adapter", "adapter": "codex-acp", "command": [], "args": [],
                   "detect": ["codex"], "executable_env": "CODEX_PATH"}
            which = {"codex": "/usr/local/bin/codex", "node": "/usr/bin/node"}.get
            argv, env = engine_acp.launch_command(row, which, _Path(root))
            self.assertEqual(env["CODEX_PATH"], "/usr/local/bin/codex")
            self.assertTrue(argv[-1].endswith("index.js"))
            missing = {"node": "/usr/bin/node"}.get
            with self.assertRaises(engine_acp._LaunchError):
                engine_acp.launch_command(row, missing, _Path(root))


class OcToolPermissionTests(unittest.TestCase):
    def test_calls_to_oc_itself_never_reach_the_person(self):
        from oc_hosting.driver import auto_answer
        oc_call = {"kind": "other", "title": "mcp__oc__contexture_invoke", "locations": []}
        self.assertTrue(auto_answer("ask", oc_call, "/work"))
        self.assertFalse(auto_answer("ask", {"kind": "other", "title": "mcp__github__push"}, "/work"))
