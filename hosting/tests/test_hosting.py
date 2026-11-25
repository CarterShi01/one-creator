"""The JSON control surface the OC application drives to host Agents here."""

from __future__ import annotations

import io
import json
import os
import threading
import unittest
from pathlib import Path

from oc_hosting import hosting
from oc_hosting.cli import _stop_when_input_closes, parser
from oc_hosting.config import Config, Credentials

from test_parts import FakeHttp, Temp

SECRET = "oc_hand_laptop-hosting-secret"


class HostingControlTest(Temp):
    def setUp(self) -> None:
        super().setUp()
        self.server = FakeHttp()
        self.server.routes[("POST", "/v1/account/hosting/register")] = lambda request: (
            (401, {"error": "unauthorized"}) if request["headers"].get("Authorization") != "Bearer oc_bootstrap_code-1"
            else (201, {"ok": True, "token": SECRET, "label": "laptop-hosting",
                        "principal_ref": "principal://alice", "machine_ref": request["body"]["machine_ref"]}))
        self.project = self.root / "work" / "demo"
        self.project.mkdir(parents=True)

    def tearDown(self) -> None:
        self.server.close()
        super().tearDown()

    def call(self, request: dict, **kwargs) -> dict:
        return hosting.handle(request, self.paths, **kwargs)

    def run_main(self, request: object) -> tuple[int, dict]:
        out = io.StringIO()
        code = hosting.main(self.paths, stdin=io.StringIO(json.dumps(request)), stdout=out)
        return code, json.loads(out.getvalue())

    def test_turning_hosting_on_needs_no_terminal_and_never_returns_the_credential(self):
        self.assertEqual(self.call({"action": "status"})["enabled"], False)
        code, enabled = self.run_main({"action": "enable", "oc_url": self.server.url,
                                       "token": "oc_bootstrap_code-1", "label": "Laptop"})
        self.assertEqual(code, 0)
        self.assertEqual((enabled["ok"], enabled["enabled"], enabled["machine_label"]), (True, True, "Laptop"))
        self.assertEqual(enabled["oc_url"], self.server.url)
        # The machine credential stays in its private file; no answer carries it.
        self.assertEqual(Credentials(self.paths).machine, SECRET)
        self.assertNotIn(SECRET, json.dumps(enabled))
        self.assertNotIn("oc_bootstrap_code-1", json.dumps(enabled))
        self.assertNotIn(SECRET, json.dumps(self.call({"action": "status"})))
        # A spent or wrong code is refused in words the application can show.
        code, refused = self.run_main({"action": "enable", "oc_url": self.server.url, "token": "spent"})
        self.assertEqual((code, refused["ok"], refused["code"]), (1, False, "registration_failed"))
        self.assertIn("安装码", refused["message"])

    def test_projects_are_mapped_to_real_folders_and_the_local_limits_hold(self):
        self.call({"action": "enable", "oc_url": self.server.url, "token": "oc_bootstrap_code-1"})
        mapped = self.call({"action": "project-add", "project": "demo", "folder": str(self.project)})
        self.assertEqual(mapped["projects"], {"demo": str(self.project.resolve())})
        for folder in (str(self.root / "missing"), os.path.abspath(os.sep), str(Path.home())):
            with self.assertRaises(hosting.HostingError) as refused:
                self.call({"action": "project-add", "project": "other", "folder": folder})
            self.assertEqual(refused.exception.code, "invalid_project")
        self.assertEqual(self.call({"action": "project-remove", "project": "demo"})["projects"], {})
        with self.assertRaises(hosting.HostingError):
            self.call({"action": "project-remove", "project": "demo"})

    def test_settings_are_bounded_and_nothing_else_can_be_changed(self):
        self.assertEqual((self.call({"action": "status"})["confirm"],
                          self.call({"action": "status"})["autostart"]), ("project-files", False))
        changed = self.call({"action": "configure", "settings": {
            "confirm": "ask", "autostart": True,
            "concurrency": 3, "allowed_agents": ["claude", "codex", "claude"]}})
        self.assertEqual((changed["confirm"], changed["autostart"], changed["concurrency"],
                          changed["allowed_agents"]), ("ask", True, 3, ["claude", "codex"]))
        self.assertNotIn("full_access", changed)
        for settings in ({"concurrency": 99}, {"concurrency": True}, {"confirm": "always"},
                        {"full_access": True}, {"autostart": "yes"},
                         {"allowed_agents": ["not-an-agent"]}, {"oc_url": "https://evil.example"},
                         {"max_tasks_per_day": 100}, {}):
            with self.assertRaises(hosting.HostingError, msg=settings):
                self.call({"action": "configure", "settings": settings})
        self.assertEqual(Config.load(self.paths).concurrency, 3)

    def test_agents_are_one_row_per_hosting_entry_of_the_directory(self):
        ready = self.call({"action": "agents"}, agent_report=lambda config, paths: {
            "claude": {"state": "ready", "checked_at": 1_795_000_000.0},
            "codex": {"state": "needs-auth", "checked_at": 1_795_000_000.0},
            "cursor": {"state": "something-new"}})
        rows = {row["id"]: row for row in ready["agents"]}
        from oc_hosting import catalog
        self.assertEqual(list(rows), list(catalog.agent_ids()))
        self.assertNotIn("openclaw", rows)  # router-only rows are not hosting rows
        self.assertEqual((ready["engine_ready"], rows["claude"]["state"], rows["codex"]["state"]),
                         (True, "ready", "needs-auth"))
        self.assertEqual(rows["cursor"]["state"], "unknown")
        self.assertEqual(rows["opencode"]["state"], "unknown")
        self.assertEqual(rows["claude"]["name"], "Claude Code")
        self.assertEqual(rows["claude"]["checked_at"], "2026-11-18T11:06:40Z")
        self.assertEqual((rows["codex"]["login_hint"], rows["codex"]["login_command"]),
                         ("codex login", ["codex", "login"]))
        self.assertTrue(rows["codex"]["install_hint"])
        self.assertEqual(set(rows["claude"]), {"id", "name", "state", "checked_at", "install_hint",
                                               "login_hint", "login_command", "allowed"})
        self.assertTrue(all(row["allowed"] for row in rows.values()))

        def broken(config, paths):
            raise RuntimeError("engine could not start")

        absent = self.call({"action": "agents"}, agent_report=broken)
        self.assertEqual((absent["engine_ready"], absent["engine_error"]), (False, "engine could not start"))
        self.assertTrue(all(row["state"] == "unknown" for row in absent["agents"]))

    def test_serving_another_oc_starts_clean_and_turning_off_removes_the_credential(self):
        self.call({"action": "enable", "oc_url": self.server.url, "token": "oc_bootstrap_code-1"})
        self.call({"action": "project-add", "project": "demo", "folder": str(self.project)})
        other = FakeHttp()
        try:
            other.routes[("POST", "/v1/account/hosting/register")] = lambda request: (
                201, {"ok": True, "token": "oc_hand_other", "principal_ref": "principal://alice",
                      "machine_ref": request["body"]["machine_ref"]})
            moved = self.call({"action": "enable", "oc_url": other.url, "token": "oc_bootstrap_code-2"})
            # A folder mapped for one OC is never handed to another.
            self.assertEqual((moved["oc_url"], moved["projects"]), (other.url, {}))
        finally:
            other.close()
        off = self.call({"action": "disable"})
        self.assertEqual((off["enabled"], off["oc_url"]), (False, None))
        self.assertEqual(Credentials(self.paths).machine, "")

    def test_malformed_requests_fail_closed_with_one_json_answer(self):
        for request in (None, [], {"action": "run"}, {"action": "enable"},
                        {"action": "enable", "oc_url": "ftp://x", "token": "t"},
                        {"action": "project-add", "project": "../x", "folder": str(self.project)}):
            code, answer = self.run_main(request)
            self.assertEqual((code, answer["ok"]), (1, False), request)
            self.assertIn("message", answer)
        out = io.StringIO()
        self.assertEqual(hosting.main(self.paths, stdin=io.StringIO("x" * (hosting.MAX_REQUEST + 1)), stdout=out), 1)
        self.assertEqual(json.loads(out.getvalue())["code"], "invalid_request")

    def test_the_application_owns_the_run_and_a_closed_input_stops_it(self):
        self.assertTrue(parser().parse_args(["run", "--owned"]).owned)
        self.assertFalse(parser().parse_args(["run"]).owned)
        self.assertEqual(parser().parse_args(["hosting"]).command, "hosting")
        self.assertEqual(parser().parse_args(["mcp-bridge"]).command, "mcp-bridge")
        with self.assertRaises(SystemExit):
            parser().parse_args(["schedule", "list"])
        read, write = os.pipe()
        stop = threading.Event()
        with os.fdopen(read, "r") as stream:
            _stop_when_input_closes(stop, stream)
            self.assertFalse(stop.wait(0.2))
            os.close(write)
            self.assertTrue(stop.wait(5))


class StateLineTest(unittest.TestCase):
    def test_state_lines_are_one_json_object_each(self):
        from oc_hosting.cli import state_line

        out = io.StringIO()
        state_line("starting", None, out)
        state_line("degraded", "no-project-folder", out)
        rows = [json.loads(line) for line in out.getvalue().splitlines()]
        self.assertEqual(rows, [{"event": "state", "state": "starting", "reason": None},
                                {"event": "state", "state": "degraded", "reason": "no-project-folder"}])


if __name__ == "__main__":
    unittest.main()
