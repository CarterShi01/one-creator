"""The driver's loop against an in-memory OC and engine."""

from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from oc_hosting.config import Config
from oc_hosting.driver import Driver
from oc_hosting.engine.base import FAILED, IDLE, WAITING_INPUT
from oc_hosting.state import State

from fakes import Clock, FakeEngine, FakeLeases


class DriverTest(unittest.TestCase):
    def setUp(self) -> None:
        disk = patch("oc_hosting.driver.shutil.disk_usage",
                     return_value=SimpleNamespace(free=20 * 1024**3))
        disk.start()
        self.addCleanup(disk.stop)
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self.tmp.name) / "demo"
        self.folder.mkdir()
        self.worktree_root = Path(self.tmp.name) / "state" / "worktrees"
        self.config = Config(oc_url="https://oc.example.test", machine_label="box",
                             agents=[], projects={"demo": str(self.folder)},
                             max_rounds=3, stall_minutes=10, max_restarts=1)
        self.oc, self.engine, self.clock = FakeLeases(), FakeEngine(), Clock()
        self.saved: list[int] = []
        self.driver = self._driver()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _driver(self, state: State | None = None) -> Driver:
        clients = {agent: self.oc.client(agent) for agent in ("claude", "codex")}
        self.states: list[tuple] = []
        return Driver(self.config, self.engine, clients, state=state, clock=self.clock,
                      save=lambda value: self.saved.append(len(value.holds)),
                      mcp_token="machine-token", wall_clock=self.clock,
                      worktree_root=self.worktree_root,
                      on_state=lambda state, reason: self.states.append((state, reason)))

    def _init_git(self) -> None:
        subprocess.run(["git", "init", "-q", str(self.folder)], check=True)
        (self.folder / "README.md").write_text("demo\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(self.folder), "add", "README.md"], check=True)
        subprocess.run(["git", "-C", str(self.folder), "-c", "user.name=OC Test",
                        "-c", "user.email=oc@example.test", "commit", "-qm", "initial"], check=True)

    def tick(self, seconds: float = 5) -> None:
        self.clock.advance(seconds)
        self.driver.tick()

    def start_one(self):
        task = self.oc.add_task()
        self.tick()
        hold = self.driver.state.holds[0]
        return task, hold, self.oc.lease(hold.token)

    # ------------------------------------------------------------------
    def test_registers_then_claims_and_opens_a_session(self):
        task, hold, lease = self.start_one()
        registered = [call for call in self.oc.calls if call[0] == "register"]
        self.assertEqual({call[1] for call in registered}, {"claude", "codex"})
        self.assertEqual(registered[0][2]["projects"], ["demo"])
        self.assertNotIn("schedules", registered[0][2])
        self.assertEqual(hold.agent, "claude")
        ref, spec = self.engine.opened[0]
        self.assertEqual(spec.workspace, str(self.folder))
        self.assertIn(hold.token, spec.first_message)
        self.assertIn("running unattended", spec.first_message)
        self.assertEqual(spec.mcp_token, "machine-token")
        self.assertEqual(spec.mcp_url, "https://oc.example.test/mcp")
        self.assertEqual(spec.labels["oc.lease"], hold.lease_id)
        self.assertIn("开始托管", lease["reports"][0])
        runtime = lease["session"]
        self.assertRegex(runtime["session_ref"], r"^hs_[a-f0-9]{24}$")
        self.assertNotEqual(runtime["session_ref"], hold.session)
        self.assertEqual(runtime["state"], "running")
        self.assertEqual((runtime["round"], runtime["restart_count"]), (1, 0))
        self.assertEqual(set(runtime), {"session_ref", "state", "activity", "round", "restart_count"})

    def test_always_mode_prepares_and_reuses_a_driver_managed_worktree(self):
        self._init_git()
        self.config.worktrees = "always"
        _, hold, _ = self.start_one()
        _, first = self.engine.opened[0]
        workspace = Path(first.workspace)
        self.assertNotEqual(workspace, self.folder)
        self.assertTrue(workspace.is_relative_to(self.worktree_root))
        branch = subprocess.run(["git", "-C", str(workspace), "branch", "--show-current"],
                                check=True, capture_output=True, text=True).stdout.strip()
        self.assertEqual(branch, "oc-demo-1-a1")
        self.assertEqual(hold.workspace, str(workspace))
        self.engine.sessions[hold.session]["status"] = FAILED
        self.tick()
        self.assertEqual(self.engine.opened[-1][1].workspace, str(workspace))

    def test_refuses_to_take_over_a_task_branch_checked_out_elsewhere(self):
        self._init_git()
        self.config.worktrees = "always"
        outside = Path(self.tmp.name) / "outside"
        subprocess.run(["git", "-C", str(self.folder), "worktree", "add", "-qb",
                        "oc-demo-1-a1", str(outside), "HEAD"], check=True)
        self.oc.add_task()
        self.tick()
        release = self.oc.lease("tok-1")["released"]
        self.assertFalse(release["blocked"])
        self.assertIn("非托管位置", release["reason"])
        self.assertEqual(self.engine.opened, [])

    def test_a_finished_turn_starts_the_next_round_until_the_limit(self):
        _, hold, lease = self.start_one()
        for expected in (2, 3):
            self.engine.finish_turn(hold.session)
            self.tick(20)
            self.assertEqual(hold.round, expected)
            self.assertIn(f"round {expected}/3", self.engine.sessions[hold.session]["messages"][-1])
        self.engine.finish_turn(hold.session)
        self.tick(20)
        self.assertEqual(lease["released"], {"reason": "已经发动 3 轮仍未提交，交给人处理",
                                             "blocked": True})
        self.assertEqual(self.driver.state.holds, [])

    def test_a_just_sent_message_is_given_time_before_the_next_round(self):
        _, hold, _ = self.start_one()
        self.engine.finish_turn(hold.session)
        self.tick(1)  # within the grace period after the first message
        self.assertEqual(hold.round, 1)

    def test_submission_ends_the_lease_and_stops_the_session(self):
        _, hold, lease = self.start_one()
        session = hold.session
        lease["state"] = "succeeded"
        self.tick()
        self.assertIn(session, self.engine.stopped)
        self.assertEqual(self.driver.state.holds, [])

    def test_a_stop_takes_effect_on_the_next_check(self):
        _, hold, lease = self.start_one()
        lease["state"] = "revoked"
        self.tick(5)
        self.assertIn(hold.session or "s1", self.engine.stopped)
        self.assertEqual(self.driver.state.holds, [])

    def test_steer_is_passed_into_the_session_once(self):
        _, hold, lease = self.start_one()
        lease["control"].update(note="Skip the flaky suite", revision=1)
        self.tick()
        self.tick()
        messages = self.engine.sessions[hold.session]["messages"]
        self.assertEqual(sum("Skip the flaky suite" in text for text in messages), 1)

    def test_waiting_for_a_person_starts_no_round_and_an_answer_wakes_it_once(self):
        _, hold, lease = self.start_one()
        lease["state"] = "waiting_human"
        self.engine.finish_turn(hold.session)
        for _ in range(5):
            self.tick(60)
        self.assertEqual(hold.round, 1)
        lease["state"], lease["answer_pending"] = "active", True
        self.tick(20)
        messages = self.engine.sessions[hold.session]["messages"]
        self.assertIn("has answered", messages[-1])
        self.engine.finish_turn(hold.session)
        self.tick(20)
        self.assertEqual(sum("has answered" in text for text in messages), 1)
        self.assertEqual(hold.round, 2)

    def test_pause_holds_rounds_and_stall(self):
        _, hold, lease = self.start_one()
        lease["control"].update(desired="pause", revision=1)
        self.engine.finish_turn(hold.session)
        self.tick(60 * 30)
        self.assertEqual((hold.round, hold.restarts), (1, 0))

    def test_a_stalled_session_is_restarted_then_given_back(self):
        _, hold, lease = self.start_one()
        first = hold.session
        self.tick(11 * 60)
        self.assertEqual(hold.restarts, 1)
        self.assertNotEqual(hold.session, first)
        self.assertIn(first, self.engine.stopped)
        self.assertIn("no activity for 10 minutes", self.engine.sessions[hold.session]["messages"][0])
        self.assertTrue(any("已重开会话" in text for text in lease["reports"]))
        self.tick(11 * 60)
        self.assertTrue(lease["released"]["blocked"])
        self.assertIn("没有动静", lease["released"]["reason"])

    def test_activity_keeps_a_long_session_alive(self):
        _, hold, _ = self.start_one()
        for _ in range(6):
            self.engine.work(hold.session)
            self.tick(5 * 60)
        self.assertEqual(hold.restarts, 0)

    def test_a_failed_session_is_restarted(self):
        _, hold, _ = self.start_one()
        self.engine.sessions[hold.session]["status"] = FAILED
        self.tick()
        self.assertEqual(hold.restarts, 1)

    def test_concurrency_slots_and_unmapped_projects(self):
        self.config.concurrency = 2
        self.oc.add_task("demo", "One")
        self.oc.add_task("other", "Elsewhere")
        self.oc.add_task("demo", "Two")
        self.tick()
        self.assertEqual(sorted(hold.slot for hold in self.driver.state.holds), [0, 1])
        elsewhere = self.oc.lease("tok-2")
        self.assertEqual(elsewhere["released"]["blocked"], False)
        self.assertIn("没有为该项目配置文件夹", elsewhere["released"]["reason"])

    def test_engine_failure_gives_the_task_back_and_backs_off(self):
        self.engine.fail_open = True
        self.oc.add_task()
        self.tick()
        self.assertFalse(self.oc.lease("tok-1")["released"]["blocked"])
        self.oc.add_task()
        self.tick(15)
        self.assertEqual(len(self.oc.queue), 1)  # no new claim during the back-off

    def test_daily_task_budget_persists_until_the_local_day_changes(self):
        self.config.max_tasks_per_day = 1
        self.oc.add_task("demo", "One")
        self.oc.add_task("demo", "Two")
        self.tick()
        first = self.driver.state.holds[0]
        self.assertEqual(self.driver.state.tasks_started, 1)
        self.oc.lease(first.token)["state"] = "succeeded"
        self.tick()
        self.assertEqual(len(self.oc.queue), 1)
        self.assertEqual(self.driver.state.holds, [])
        self.tick(24 * 60 * 60)
        self.assertEqual(len(self.driver.state.holds), 1)
        self.assertEqual(self.driver.state.tasks_started, 1)

    def test_whole_task_wall_time_budget_hands_work_back(self):
        self.config.max_task_minutes = 10
        _, hold, lease = self.start_one()
        self.tick(10 * 60 + 1)
        self.assertTrue(lease["released"]["blocked"])
        self.assertIn("10 分钟预算", lease["released"]["reason"])
        self.assertIn(hold.session or "s1", self.engine.stopped)

    def test_low_disk_releases_without_consuming_daily_budget_and_backs_off(self):
        self.config.min_free_disk_gb = 5
        self.oc.add_task()
        with patch("oc_hosting.driver.shutil.disk_usage",
                   return_value=SimpleNamespace(free=4 * 1024**3)):
            self.tick()
        lease = self.oc.lease("tok-1")
        self.assertFalse(lease["released"]["blocked"])
        self.assertIn("磁盘可用空间不足", lease["released"]["reason"])
        self.assertEqual(self.driver.state.tasks_started, 0)
        self.oc.add_task()
        self.tick(60)
        self.assertEqual(len(self.oc.queue), 1)

    def test_unreachable_oc_keeps_the_session_running(self):
        _, hold, _ = self.start_one()
        self.oc.unreachable = True
        self.tick(60)
        self.assertEqual(len(self.driver.state.holds), 1)
        self.assertNotIn(hold.session, self.engine.stopped)

    def test_shutdown_hands_everything_back(self):
        _, hold, lease = self.start_one()
        self.driver.shutdown()
        self.assertEqual(lease["released"]["blocked"], False)
        self.assertIn("停止了托管", lease["released"]["reason"])
        self.assertEqual(self.driver.state.holds, [])

    def test_recovery_resumes_live_leases_and_drops_ended_ones(self):
        _, hold, lease = self.start_one()
        other_task = self.oc.add_task("demo", "Second")
        self.config.concurrency = 2
        self.tick(10)
        second = self.driver.state.holds[1]
        self.oc.lease(second.token)["state"] = "expired"
        self.engine.sessions[hold.session]["status"] = "gone"
        saved = State(holds=list(self.driver.state.holds))
        self.driver = self._driver(state=saved)
        self.tick()
        self.assertEqual([row.lease_id for row in self.driver.state.holds], [hold.lease_id])
        self.assertIn("Hosting restarted", self.engine.opened[-1][1].first_message)
        self.assertEqual(other_task["title"], "Second")

    def test_only_ready_and_allowed_agents_register_and_claim(self):
        self.engine.ready = {"claude": "needs-auth", "codex": "ready"}
        self.oc.add_task()
        self.tick()
        registered = {call[1] for call in self.oc.calls if call[0] == "register"}
        self.assertEqual(registered, {"codex"})
        self.assertEqual(self.driver.state.holds[0].agent, "codex")
        self.assertEqual(self.engine.opened[0][1].agent, "codex")
        self.config.agents = ["claude"]
        self.assertEqual(self.driver.refresh_agents()["codex"], "ready")
        self.assertEqual(self.driver.active, [])

    def test_engine_not_ready_claims_nothing(self):
        self.engine.ready_failures = 1
        self.oc.add_task()
        self.tick()
        self.assertEqual(self.driver.state.holds, [])
        self.tick(61)
        self.assertEqual(len(self.driver.state.holds), 1)


    # ------------------------------------------------------ permissions
    def test_ask_level_relays_every_request_and_applies_the_persons_answer(self):
        self.config.confirm = "ask"
        _, hold, lease = self.start_one()
        request = self.engine.ask(hold.session, kind="read", locations=[str(self.folder / "a.txt")])
        self.tick()
        self.assertEqual(lease["asked"][0]["tool"], {"kind": "read", "title": "Run npm install"})
        self.assertEqual(lease["asked"][0]["options"], ["allow_once", "allow_always", "reject"])
        self.assertEqual(self.engine.answers, [])
        # Waiting for the person is not a stall, however long it takes.
        for _ in range(4):
            self.tick(20 * 60)
        self.assertEqual((hold.restarts, len(lease["asked"])), (0, 1))
        self.assertTrue(any("在等你确认" in text for text in lease["reports"]))
        lease["state"], lease["answer_pending"] = "active", True
        lease["answer"] = {"question_id": "q_1", "text": "allow_always", "delivered": False}
        self.tick()
        self.assertEqual(self.engine.answers, [(hold.session, request["id"], "always")])
        self.assertTrue(any("这个会话里始终允许" in text for text in lease["reports"]))
        self.assertEqual(hold.permission, {})

    def test_an_unknown_answer_rejects(self):
        self.config.confirm = "ask"
        _, hold, lease = self.start_one()
        request = self.engine.ask(hold.session)
        self.tick()
        lease["state"], lease["answer_pending"] = "active", True
        lease["answer"] = {"text": "sure, why not"}
        self.tick()
        self.assertEqual(self.engine.answers, [(hold.session, request["id"], "no")])

    def test_project_files_level_allows_looking_and_editing_inside_the_folder_only(self):
        _, hold, lease = self.start_one()
        inside = self.engine.ask(hold.session, kind="edit", locations=[str(self.folder / "src" / "a.py")])
        self.tick()
        self.assertEqual(self.engine.answers[-1], (hold.session, inside["id"], "yes"))
        self.engine.ask(hold.session, kind="read", locations=["/etc/passwd"])
        self.tick()
        self.assertEqual(len(lease["asked"]), 1)
        lease["state"], lease["answer_pending"] = "active", True
        lease["answer"] = {"text": "reject"}
        self.tick()
        self.assertEqual(self.engine.answers[-1][2], "no")
        self.engine.ask(hold.session, kind="execute", locations=[str(self.folder)])
        self.tick()
        self.assertEqual(len(lease["asked"]), 2)

    def test_never_level_allows_once_without_asking(self):
        self.config.confirm = "never"
        _, hold, lease = self.start_one()
        request = self.engine.ask(hold.session, kind="execute")
        self.tick()
        self.assertEqual(self.engine.answers, [(hold.session, request["id"], "yes")])
        self.assertEqual(lease["asked"], [])

    def test_a_wait_that_ends_without_an_answer_is_said_and_the_lease_ending_hands_back(self):
        self.config.confirm = "ask"
        _, hold, lease = self.start_one()
        self.engine.ask(hold.session)
        self.tick()
        lease["state"] = "expired"
        self.tick()
        self.assertEqual(self.driver.state.holds, [])
        self.assertIn(hold.session or "s1", self.engine.stopped)

    def test_an_agent_that_needs_to_sign_in_is_handed_back_not_restarted(self):
        _, hold, lease = self.start_one()
        session = self.engine.sessions[hold.session]
        session["status"], session["detail"] = FAILED, "needs-auth"
        self.tick()
        self.assertEqual(lease["released"]["blocked"], False)
        self.assertIn("登录", lease["released"]["reason"])
        self.assertEqual(len(self.engine.opened), 1)

    # ------------------------------------------------------ state lines
    def test_state_is_said_once_per_change_with_a_closed_reason(self):
        self.config.projects = {}
        self.tick()
        self.assertEqual(self.states[-1], ("degraded", "no-project-folder"))
        self.tick()
        self.assertEqual(self.states.count(("degraded", "no-project-folder")), 1)
        self.config.projects = {"demo": str(self.folder)}
        self.tick()
        self.assertEqual(self.states[-1], ("ready", None))
        self.engine.ready = {"claude": "needs-auth", "codex": "not-installed"}
        self.driver.register()
        self.tick()
        self.assertEqual(self.states[-1], ("degraded", "no-agent-ready"))

    def test_an_unreachable_oc_and_the_daily_cap_are_said(self):
        self.config.max_tasks_per_day = 1
        self.oc.add_task()
        self.tick()
        self.assertEqual(self.states[-1], ("degraded", "daily-cap-reached"))
        self.oc.unreachable = True
        self.tick()
        self.assertEqual(self.states[-1], ("degraded", "oc-unreachable"))

    def test_a_running_driver_says_stopping_when_it_ends(self):
        import threading
        stop = threading.Event()
        stop.set()
        self.driver.run(stop)
        self.assertEqual(self.states[-1], ("stopping", None))


if __name__ == "__main__":
    unittest.main()
