"""End to end on one machine: the real OC App MCP over HTTP and the real hosting driver.

Only the Agent session is scripted: the test plays the Agent through the same
MCP endpoint and credential hosting would hand to Claude Code or Codex.

Run with OC's interpreter from the repository root:

    PYTHONPATH=.:hosting:hosting/tests .venv/bin/python -m unittest hosting.tests.test_e2e_real_oc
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

try:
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
except ImportError as missing:  # run from the repository root with OC's interpreter
    raise unittest.SkipTest(f"needs OC on PYTHONPATH: {missing}") from None

from oc_hosting.config import Config
from oc_hosting.driver import Driver
from oc_hosting.oc import LeaseClient, McpSession, OCError
from oc_hosting.state import State

from fakes import Clock, FakeEngine

NOW = "2026-11-10T08:00:00+00:00"
ANY_AGENT = {
    "state": "no_team_required", "assignments": [], "alternatives": [],
    "rationale": "Any Agent on the hosting computer may run it.", "capability_gaps": [],
}
MACHINE = "machine://build-01"


@contextmanager
def real_oc():
    with tempfile.TemporaryDirectory(prefix="hosting-e2e-") as directory, \
            content_fixture(directory) as content:
        root = Path(directory)
        path = root / "object.db"
        store = account_store(path)
        with bind(store):
            users.ensure_owner("alice")
            tokens = {label: credentials.issue(label, owner="alice", engine="mcp")["token"]
                      for label in ("build-01-hosting", "laptop-claude")}
        ObjectDbProjectRepository(factory=store.factory).put(Project.model_validate({
            "slug": "apollo", "title": "Apollo", "tags": ["category:product"],
            "description": "Project apollo.", "owner_ref": "principal://alice",
            "revision": 1, "created_at": NOW, "updated_at": NOW,
        }), expected_revision=None)
        environment = {**content.environment, "OC_RUNTIME_PROFILE": "personal",
                       "OC_ACCOUNT_SESSION_SECRET": "hosting-e2e-session-secret-0123456789"}
        with patch.dict(os.environ, environment, clear=False), bind(store):
            services = ApplicationServices(goal_db_path=path, storage_root=directory,
                                           principal="alice", founder=True)

            class Runtime(Channels):
                def __init__(self):
                    self.services = services

            compiled = compile_application(Contexture(name="hosting-e2e", roots=(WorkRole,),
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
    return re.search(r"never show it to anyone\): (\S+)", message).group(1)


class HostingEndToEndTest(unittest.TestCase):
    def test_unattended_tasks_through_the_real_lease_contract(self):
        with real_oc() as (services, tokens, base, root):
            work, leases = services.work_api, services.work_lease_api
            folder = root / "apollo-checkout"
            folder.mkdir()
            unattended = work.create_task(
                "Refactor the parser", project="apollo", execution_mode="automatic",
                allocation=ANY_AGENT, acceptance=["Parser tests pass"], unattended=True,
            )["task"]

            # An ordinary Agent connected to the same OC is never offered it.
            laptop = LeaseClient(McpSession(base, tokens["laptop-claude"]), "claude", machine="")
            plain = laptop.session.invoke("work/claim/next-task",
                                          {"agent": "claude", "project": "apollo"})
            self.assertIsNone(plain["work"])
            self.assertIn("runs on a hosting computer",
                          {row["reason"] for row in plain.get("skipped") or ()})

            config = Config(oc_url=base, machine_label="build-01", machine_ref=MACHINE,
                            agents=["claude"], projects={"apollo": str(folder)},
                            max_rounds=4, stall_minutes=10, poll_seconds=5, confirm="ask")
            second_task = work.create_task(
                "Nightly dependency audit", project="apollo", execution_mode="automatic",
                allocation=ANY_AGENT, acceptance=["Audit written"], unattended=True,
            )["task"]
            hosting_token = tokens["build-01-hosting"]
            client = LeaseClient(McpSession(base, hosting_token), "claude", machine=MACHINE)
            engine, clock, state = FakeEngine(), Clock(), State()
            driver = Driver(config, engine, {"claude": client}, state=state, clock=clock,
                            mcp_token=hosting_token)

            def tick(seconds=5):
                clock.advance(seconds)
                driver.tick()

            # Hosting registers, then claims the unattended Task first (oldest id).
            tick()
            self.assertEqual(len(driver.state.holds), 1)
            hold = driver.state.holds[0]
            self.assertEqual(hold.task_id, str(unattended["id"]))
            ref, spec = engine.opened[0]
            self.assertEqual(spec.mcp_url, base + "/mcp")
            token = _token(spec.first_message)
            view = leases.task_lease(str(unattended["id"]))
            self.assertEqual(view["lease"]["holder"]["machine"], MACHINE)
            self.assertIn("开始托管", view["lease"]["last_progress"]["summary"])

            # The person sees the computer on call.
            machines = leases.dispatch_status()["machines"]
            self.assertEqual(machines[0]["machine"], MACHINE)
            self.assertTrue(machines[0]["online"])
            self.assertEqual(machines[0]["projects"], ["apollo"])

            # The Agent asks to run a command: the person answers in OC, the answer reaches it.
            request = engine.ask(ref, kind="execute", title="Run npm install")
            tick()
            question = leases.task_lease(str(unattended["id"]))["lease"]["question"]
            self.assertEqual(question["options"], ["allow_once", "allow_always", "reject"])
            for _ in range(3):
                tick(15 * 60)
            self.assertEqual((hold.restarts, engine.answers), (0, []))
            leases.answer_question(str(unattended["id"]), "allow_once")
            tick()
            self.assertEqual(engine.answers, [(ref, request["id"], "yes")])

            # The session (played by the test) works through the same credential.
            agent = McpSession(base, hosting_token)
            agent.invoke("work/claim/report-progress", {"lease": token, "summary": "Read the code"})
            engine.finish_turn(ref)
            tick(20)
            self.assertEqual(hold.round, 2)
            self.assertIn("round 2/4", engine.sessions[ref]["messages"][-1])

            # A direction from the person reaches the session within one check.
            leases.control_task(str(unattended["id"]), "steer", note="Keep the API stable")
            tick()
            self.assertIn("Keep the API stable", engine.sessions[ref]["messages"][-1])

            # Ask, wait without rounds, answer, wake once.
            agent.invoke("work/claim/ask-human", {"lease": token, "question": "Rename the module?"})
            engine.finish_turn(ref)
            for _ in range(3):
                tick(60)
            self.assertEqual(hold.round, 2)
            leases.answer_question(str(unattended["id"]), "Yes, rename it")
            tick(20)
            self.assertIn("has answered", engine.sessions[ref]["messages"][-1])
            answer = agent.invoke("work/claim/report-progress",
                                  {"lease": token, "summary": "Renaming"})["answer"]
            self.assertEqual(answer["text"], "Yes, rename it")

            # Evidence, then submission by the session; hosting ends the session.
            subject = unattended["ref"]
            work.write_context(subject, ref="findings.md", body="Parser refactored.")
            work.write_context(subject, ref="acceptance.md",
                               body="Tests pass.\n\nOC-ACCEPTANCE: PASS\n")
            submitted = agent.invoke("work/claim/submit-task", {"lease": token, "summary": "Done"})
            self.assertTrue(submitted["ok"], submitted)
            tick()
            self.assertIn(ref, engine.stopped)
            self.assertEqual(work.get_task(str(unattended["id"]))["status"], "done")

            # The second Task is claimed next; a stop takes effect on the next check.
            tick(10)
            second = driver.state.holds[0]
            self.assertEqual(second.task_id, str(second_task["id"]))
            leases.control_task(second.task_id, "stop", note="Not tonight")
            tick()
            self.assertEqual(driver.state.holds, [])
            self.assertIn(second.session or engine.opened[-1][0], engine.stopped)
            self.assertEqual(work.get_task(second.task_id)["status"], "blocked")

            # A token that is not this principal's is refused, not ignored.
            with self.assertRaises(OCError):
                client.check("not-a-real-token")


if __name__ == "__main__":
    unittest.main()
