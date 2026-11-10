"""End to end on one machine: the real OC App MCP over HTTP and the real Autopilot driver.

Only the Agent session is scripted: the test plays the Agent through the same
MCP endpoint and credential the Autopilot would hand to Claude Code or Codex.

Run with OC's interpreter from the repository root:

    PYTHONPATH=.:autopilot:autopilot/tests .venv/bin/python -m unittest autopilot.tests.test_e2e_real_oc
"""

from __future__ import annotations

import json
import os
import re
import socket
import tempfile
import threading
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from contexture import Channels, Contexture
from contexture.server import Auth, ContextureOptions, compile_application
import uvicorn

from oc_app.bootstrap.services import ApplicationServices
from oc_app.capabilities.work import WorkRole
from oc_app.hosts.service.mcp import build_mcp_surface
from oc_app.modules.account.adapters import credentials, users
from oc_app.modules.account.adapters.credentials import AccountCredentialTokenVerifier
from oc_app.modules.project.adapters import ObjectDbProjectRepository
from oc_app.modules.project.domain import Project
from oc_app.tests.account_sql_fixture import account_store, bind
from oc_app.tests.content_fixture import content_fixture

from oc_autopilot.config import Config, Schedule
from oc_autopilot.driver import Driver
from oc_autopilot.engine.base import IDLE
from oc_autopilot.oc import LeaseClient, McpSession, OCError
from oc_autopilot.schedules import ANY_AGENT, ScheduleRunner
from oc_autopilot.state import State

from fakes import Clock, FakeEngine

NOW = "2026-11-10T08:00:00+00:00"
MACHINE = "machine://build-01"


@contextmanager
def real_oc():
    with tempfile.TemporaryDirectory(prefix="autopilot-e2e-") as directory, \
            content_fixture(directory) as content:
        root = Path(directory)
        path = root / "object.db"
        store = account_store(path)
        with bind(store):
            users.ensure_owner("alice")
            tokens = {label: credentials.issue(label, owner="alice", engine="mcp")["token"]
                      for label in ("build-01-autopilot", "laptop-claude")}
        ObjectDbProjectRepository(factory=store.factory).put(Project.model_validate({
            "slug": "apollo", "title": "Apollo", "tags": ["category:product"],
            "description": "Project apollo.", "owner_ref": "principal://alice",
            "revision": 1, "created_at": NOW, "updated_at": NOW,
        }), expected_revision=None)
        environment = {**content.environment, "OC_RUNTIME_PROFILE": "personal",
                       "OC_ACCOUNT_SESSION_SECRET": "autopilot-e2e-session-secret-0123456789"}
        with patch.dict(os.environ, environment, clear=False), bind(store):
            services = ApplicationServices(goal_db_path=path, storage_root=directory,
                                           principal="alice", founder=True)

            class Runtime(Channels):
                def __init__(self):
                    self.services = services

            compiled = compile_application(Contexture(name="autopilot-e2e", roots=(WorkRole,),
                                                      channels=Runtime))
            sock = socket.socket()
            sock.bind(("127.0.0.1", 0))
            base = f"http://127.0.0.1:{sock.getsockname()[1]}"
            auth = Auth(verifier=AccountCredentialTokenVerifier(store=store),
                        issuer="https://fixture.test", resource=base + "/mcp")
            surface = build_mcp_surface(compiled, ContextureOptions(
                transport="streamable-http", auth=auth, sdk_overrides={"json_response": True}))
            server = uvicorn.Server(uvicorn.Config(surface.application, log_level="critical",
                                                   lifespan="on"))
            ready = threading.Event()
            original = server.startup

            async def startup(*args, **kwargs):
                await original(*args, **kwargs)
                ready.set()

            server.startup = startup
            thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
            thread.start()
            try:
                if not ready.wait(30):
                    raise AssertionError("OC MCP server did not start")
                yield services, tokens, base, root
            finally:
                server.should_exit = True
                thread.join(10)
                sock.close()


def _token(message: str) -> str:
    return re.search(r"不要展示给任何人）：(\S+)", message).group(1)


class AutopilotEndToEndTest(unittest.TestCase):
    def test_unattended_tasks_through_the_real_lease_contract(self):
        with real_oc() as (services, tokens, base, root):
            work, leases = services.work_api, services.work_lease_api
            folder = root / "apollo-checkout"
            folder.mkdir()
            unattended = work.create_task(
                "apollo", "Refactor the parser", execution_mode="automatic",
                allocation=ANY_AGENT, acceptance=["Parser tests pass"], unattended=True,
            )["task"]

            # An ordinary Agent connected to the same OC is never offered it.
            laptop = LeaseClient(McpSession(base, tokens["laptop-claude"]), "claude", machine="")
            plain = laptop.session.invoke("work/claim/next-task",
                                          {"agent": "claude", "project": "apollo"})
            self.assertIsNone(plain["work"])
            self.assertIn("runs on OC Autopilot",
                          {row["reason"] for row in plain.get("skipped") or ()})

            config = Config(oc_url=base, machine_label="build-01", machine_ref=MACHINE,
                            agents=["claude"], projects={"apollo": str(folder)},
                            max_rounds=4, stall_minutes=10, poll_seconds=5,
                            schedules=[Schedule(id="nightly", project="apollo",
                                                title="Nightly dependency audit",
                                                every_minutes=60)])
            autopilot_token = tokens["build-01-autopilot"]
            client = LeaseClient(McpSession(base, autopilot_token), "claude", machine=MACHINE)
            engine, clock, state = FakeEngine(), Clock(), State()
            schedules = ScheduleRunner(config, state, client)
            driver = Driver(config, engine, {"claude": client}, state=state, clock=clock,
                            schedules=schedules, mcp_token=autopilot_token)

            def tick(seconds=5):
                clock.advance(seconds)
                driver.tick()

            # The Autopilot registers, then claims the unattended Task first (oldest id).
            tick()
            self.assertEqual(len(driver.state.holds), 1)
            hold = driver.state.holds[0]
            self.assertEqual(hold.task_id, str(unattended["id"]))
            ref, spec = engine.opened[0]
            self.assertEqual(spec.mcp_url, base + "/mcp")
            token = _token(spec.first_message)
            view = leases.task_lease("apollo", str(unattended["id"]))
            self.assertEqual(view["lease"]["holder"]["machine"], MACHINE)
            self.assertIn("开工", view["lease"]["last_progress"]["summary"])

            # The schedule created its own unattended Task for this machine.
            created = [row for row in work.list_tasks("apollo")["tasks"]
                       if row["title"] == "Nightly dependency audit"]
            self.assertEqual(len(created), 1)
            self.assertIs(created[0]["execution"]["unattended"], True)
            self.assertEqual(created[0]["execution"]["machine"], MACHINE)

            # The person sees the machine on call, with its schedule.
            machines = leases.dispatch_status()["machines"]
            self.assertEqual(machines[0]["machine"], MACHINE)
            self.assertTrue(machines[0]["online"])
            self.assertEqual(machines[0]["schedules"][0]["id"], "nightly")
            self.assertEqual(machines[0]["projects"], ["apollo"])

            # The session (played by the test) works through the same credential.
            agent = McpSession(base, autopilot_token)
            agent.invoke("work/claim/report-progress", {"lease": token, "summary": "Read the code"})
            engine.finish_turn(ref)
            tick(20)
            self.assertEqual(hold.round, 2)
            self.assertIn("第 2/4 轮", engine.sessions[ref]["messages"][-1])

            # A direction from the person reaches the session within one check.
            leases.control_task("apollo", str(unattended["id"]), "steer", note="Keep the API stable")
            tick()
            self.assertIn("Keep the API stable", engine.sessions[ref]["messages"][-1])

            # Ask, wait without rounds, answer, wake once.
            agent.invoke("work/claim/ask-human", {"lease": token, "question": "Rename the module?"})
            engine.finish_turn(ref)
            for _ in range(3):
                tick(60)
            self.assertEqual(hold.round, 2)
            leases.answer_question("apollo", str(unattended["id"]), "Yes, rename it")
            tick(20)
            self.assertIn("已经有人回答", engine.sessions[ref]["messages"][-1])
            answer = agent.invoke("work/claim/report-progress",
                                  {"lease": token, "summary": "Renaming"})["answer"]
            self.assertEqual(answer["text"], "Yes, rename it")

            # Evidence, then submission by the session; the Autopilot ends the session.
            subject = unattended["ref"]
            work.write_context(subject, ref="findings.md", body="Parser refactored.")
            work.write_context(subject, ref="acceptance.md",
                               body="Tests pass.\n\nOC-ACCEPTANCE: PASS\n")
            submitted = agent.invoke("work/claim/submit-task", {"lease": token, "summary": "Done"})
            self.assertTrue(submitted["ok"], submitted)
            tick()
            self.assertIn(ref, engine.stopped)
            self.assertEqual(work.get_task("apollo", str(unattended["id"]))["status"], "done")

            # The scheduled Task is claimed next; a stop takes effect on the next check.
            tick(10)
            second = driver.state.holds[0]
            self.assertEqual(second.title, "Nightly dependency audit")
            leases.control_task("apollo", second.task_id, "stop", note="Not tonight")
            tick()
            self.assertEqual(driver.state.holds, [])
            self.assertIn(second.session or engine.opened[-1][0], engine.stopped)
            self.assertEqual(work.get_task("apollo", second.task_id)["status"], "blocked")

            # The schedule does not fire twice in its period.
            tick(30)
            again = [row for row in work.list_tasks("apollo")["tasks"]
                     if row["title"] == "Nightly dependency audit"]
            self.assertEqual(len(again), 1)

            # A token that is not this principal's is refused, not ignored.
            with self.assertRaises(OCError):
                client.check("not-a-real-token")


if __name__ == "__main__":
    unittest.main()
