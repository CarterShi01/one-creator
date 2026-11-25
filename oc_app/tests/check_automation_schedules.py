#!/usr/bin/env python3
"""Automation in two lines: schedules settled on pull, the router's measured
interval, the consent-page binding, answerable items and held pushes."""

from pathlib import Path
from tempfile import TemporaryDirectory

from oc_app.modules.automation.inbox import (
    BoundMessageSink, MessageActor, MessageApplication, ObjectDbMessageRepository,
)
from oc_app.modules.automation.inbox.domain import is_external, module_of
from oc_app.modules.automation.router import (
    AutomationActor, AutomationApplication, SqlAutomationRepository,
)
from oc_app.modules.automation.router.application import RouterPushGate
from oc_app.modules.automation.router.domain import seat_health
from oc_app.modules.automation.schedules.adapters import SqlScheduleRepository
from oc_app.modules.automation.schedules.application import PRODUCER_ID, ScheduleApplication
from oc_app.modules.automation.schedules.domain import canonical_trigger, next_due, parse_time
from oc_app.tests.check_automation import Leases, Work, refused


def check_triggers() -> None:
    for bad in ({"kind": "interval", "minutes": 5}, {"kind": "daily", "at": "25:00"},
                {"kind": "weekly", "days": [7], "at": "09:00"}, {"kind": "cron"}):
        refused(lambda bad=bad: canonical_trigger(bad), ValueError)
    shanghai = next_due({"kind": "daily", "at": "09:00"}, "Asia/Shanghai",
                        parse_time("2026-11-24T02:00:00Z"))
    assert shanghai.isoformat() == "2026-11-25T01:00:00+00:00", shanghai
    assert next_due({"kind": "once", "at": "2026-11-01T10:00"}, "UTC",
                    parse_time("2026-11-24T00:00:00Z")) is None


def main() -> None:
    check_triggers()
    with TemporaryDirectory(prefix="oc-automation-schedules-") as directory:
        path = Path(directory) / "object.db"
        from oc_app.bootstrap.storage import storage_runtime
        storage_runtime(path).initialize()
        now = {"value": "2026-11-24T00:00:00Z"}
        clock = lambda: now["value"]
        who = {"value": AutomationActor("carter")}
        messages = MessageApplication(
            ObjectDbMessageRepository(path), actor=lambda: MessageActor("carter"),
            clock=clock, principal_exists=lambda ref: True,
        )
        work, leases = Work(), Leases()
        repository = SqlAutomationRepository(path)
        schedules = ScheduleApplication(
            repository=SqlScheduleRepository(path), work=work,
            sink=lambda: BoundMessageSink(messages, PRODUCER_ID, lambda: "principal://carter"),
            principal=lambda: "principal://carter",
            author=lambda: {"kind": "router" if who["value"].kind == "agent" else "person",
                            "label": who["value"].label}, clock=clock,
        )
        directory_rows = [
            {"id": "openclaw", "name": "OpenClaw", "verified": False, "roles": ["router"],
             "connect": {"lines": ["openclaw mcp set oc …"], "then": "同意一次。"},
             "resident": {"schedule_recipe": "用 openclaw automations 建一个每 5 分钟的任务。"}},
            {"id": "claude", "name": "Claude Code", "verified": False, "roles": ["hosting"],
             "connect": None, "resident": None},
        ]
        app = AutomationApplication(
            repository=repository, messages=messages, work=work, leases=leases,
            actor=lambda: who["value"], clock=clock, module_of=module_of, external=is_external,
            connections=lambda: [{"client_id": "oc-oauth-claw", "label": "OpenClaw",
                                  "agent": "openclaw"}],
            schedules=schedules, directory=lambda: directory_rows,
        )
        router = AutomationActor("carter", client_id="oc-oauth-claw", label="OpenClaw", kind="agent")

        # ---- the sentence names the Agent's own scheduling recipe; "other" is offered
        overview = app.overview()
        assert [row["id"] for row in overview["agents"]] == ["openclaw", "other"]
        assert "openclaw automations" in app.router_sentence("openclaw")
        assert "每 5 分钟" in app.router_sentence("")
        intent = app.set_seat_intent("openclaw")
        assert intent["intent"]["agent"] == "openclaw"
        who["value"] = router
        refused(lambda: app.set_seat_intent(""))
        who["value"] = AutomationActor("carter")

        # ---- the consent page preselects the router role, then binds the seat
        choices = app.consent_choices("carter", "OpenClaw Gateway")
        assert choices["router_preselected"] and choices["agent"] == "openclaw"
        bound = app.bind_at_consent("carter", "oc-oauth-claw", "OpenClaw", "openclaw", "router")
        assert bound["seat"]["client_id"] == "oc-oauth-claw"
        assert repository.intent("principal://carter") is None
        assert not app.consent_choices("carter", "x")["router_preselected"]
        worker = app.bind_at_consent("carter", "oc-oauth-other", "Codex", "codex", "work")
        assert worker["changed"] is False and repository.seat("principal://carter")["client_id"] == "oc-oauth-claw"

        # ---- health: three check-ins 30 minutes apart read as "slow"
        who["value"] = router
        for stamp in ("2026-11-24T00:00:00Z", "2026-11-24T00:20:00Z", "2026-11-24T00:40:00Z"):
            now["value"] = stamp
            checked = app.check_in()
        assert checked["measured_interval_seconds"] == 1200
        assert seat_health(repository.seat("principal://carter"), now=now["value"]) == "slow"
        for minute in (45, 50, 55, 60, 65):
            now["value"] = f"2026-11-24T{minute // 60:02d}:{minute % 60:02d}:00Z"
            app.check_in()
        assert seat_health(repository.seat("principal://carter"), now=now["value"]) == "on"
        who["value"] = AutomationActor("carter")
        assert app.overview()["interval_seconds"] == 300

        # ---- schedules: a person saves one; nothing happens until someone comes by
        now["value"] = "2026-11-24T01:10:00Z"
        daily = app.save_schedule(what="整理昨天的会话", trigger={"kind": "daily", "at": "09:00"},
                                  timezone="Asia/Shanghai", project="site")["schedule"]
        assert daily["next_due_at"] == "2026-11-25T01:00:00Z" and daily["when"] == "每天 09:00"
        ask = app.save_schedule(name="周报", what="写本周进展", mode="ask",
                                trigger={"kind": "interval", "minutes": 60})["schedule"]
        assert ask["next_due_at"] == "2026-11-24T02:10:00Z"
        refused(lambda: app.save_schedule(what="x", trigger={"kind": "interval", "minutes": 1}),
                ValueError)
        who["value"] = router
        refused(lambda: app.save_schedule(what="x", trigger={"kind": "daily", "at": "08:00"}))
        refused(lambda: app.router_set_schedule("save", "", what="x",
                                                trigger={"kind": "daily", "at": "08:00"}), ValueError)
        made = app.router_set_schedule("save", "每天八点提醒我看告警", what="看告警",
                                       trigger={"kind": "daily", "at": "08:00"},
                                       timezone="Asia/Shanghai")
        assert made["schedule"]["created_by"]["kind"] == "router"
        assert len(app.router_schedules()["schedules"]) == 3
        who["value"] = AutomationActor("carter")

        # Two days pass with nobody around: the hourly one owes one run, the rest missed.
        now["value"] = "2026-11-26T01:30:00Z"
        assert len(work.tasks) == 0
        app.attention()  # the person opening OC settles their own schedules
        listed = {row["name"]: row for row in app.list_schedules()["schedules"]}
        assert listed["整理昨天的会话"]["last_run"]["outcome"] == "task"
        assert listed["整理昨天的会话"]["next_due_at"] == "2026-11-27T01:00:00Z"
        assert listed["周报"]["last_run"]["outcome"] == "asked"
        assert app.list_schedules()["missed_last_day"] > 0
        titles = sorted(task["title"] for task in work.tasks.values())
        assert titles == ["整理昨天的会话", "看告警"], titles
        made_task = next(task for task in work.tasks.values() if task["title"] == "整理昨天的会话")
        assert made_task["unattended"] is True and made_task["project"] == "site"
        assert made_task["idempotency_key"].startswith("schedule-")
        origin = app.task_origin(f"work://task/{made_task['id']}")["schedule"]
        assert origin["name"] == "整理昨天的会话" and origin["when"] == "每天 09:00"
        # Settling twice changes nothing.
        before = len(work.tasks)
        assert app.settle_schedules("person")["settled"] == []
        assert len(work.tasks) == before

        # The ask-first one is a Message the person answers in the list.
        mine = app.list_messages("you")["messages"]
        due = next(item for item in mine if item["message"]["message_type"] == "automation.schedule.due")
        assert due["answer"]["kind"] == "schedule" and due["type"]["id"] == "schedule"
        started = app.answer_schedule(due["answer"]["schedule_id"], due["answer"]["slot"], True)
        assert started["run"]["outcome"] == "task" and len(work.tasks) == before + 1
        refused(lambda: app.answer_schedule(due["answer"]["schedule_id"], due["answer"]["slot"]),
                KeyError)

        # Pausing stops it; resuming starts counting from now, never catching up.
        app.set_schedule_state(listed["周报"]["schedule_id"], "paused")
        now["value"] = "2026-11-27T05:00:00Z"
        app.settle_schedules("person")
        resumed = app.set_schedule_state(listed["周报"]["schedule_id"], "on")["schedule"]
        assert resumed["next_due_at"] == "2026-11-27T06:00:00Z"
        ran = app.run_schedule_now(listed["周报"]["schedule_id"])
        assert ran["run"]["task_ref"]
        app.remove_schedule(listed["周报"]["schedule_id"])
        assert len(app.list_schedules()["schedules"]) == 2

        # ---- a permission question is answerable right in the list
        sink = BoundMessageSink(messages, "work.dispatch", lambda: "principal://carter")
        sink.publish(source_event_key="waiting:l9:q9", message_type="work.lease.waiting",
                     summary="Task #9 的执行正在等你回答",
                     subject_refs=("work://task/9", "task://lease/l9"),
                     occurred_at=now["value"])
        leases.held = [{"lease_id": "l9", "task_id": "9", "project": "site",
                        "state": "waiting_human", "holder": {"label": "build-01", "agent": "codex"},
                        "question": {"id": "q9", "text": "Run npm install?", "kind": "permission",
                                     "options": ["allow_once", "allow_always", "reject"],
                                     "tool": {"kind": "execute", "title": "npm install"}}}]
        item = next(row for row in app.list_messages("you")["messages"]
                    if row["message"]["message_type"] == "work.lease.waiting")
        assert item["answer"]["kind"] == "permission" and item["answer"]["tool"]["title"] == "npm install"
        assert [option["label"] for option in item["answer"]["options"]] == [
            "允许一次", "这个任务里始终允许", "拒绝"]

        # ---- pushes wait while the router is on duty, then go out if nobody acted
        pushed = []
        gate = RouterPushGate(lambda message: pushed.append(message) or {"delivered": 1},
                              repository, clock)
        who["value"] = router
        app.check_in()
        who["value"] = AutomationActor("carter")
        normal = {"message_id": "m1", "recipient_ref": "principal://carter", "priority": "high"}
        urgent = {"message_id": "m2", "recipient_ref": "principal://carter", "priority": "urgent"}
        assert gate.publish(normal)["deferred"] and gate.publish(urgent) and pushed == [urgent]
        assert gate.release_due(lambda message: True) == 0  # still inside the grace time
        now["value"] = "2026-11-27T05:11:00Z"
        assert gate.release_due(lambda message: True) == 1 and pushed[-1] == normal
        assert not repository.seat("principal://carter").get("deferred_push")
        gate.publish(normal)
        now["value"] = "2026-11-27T05:22:00Z"
        assert gate.release_due(lambda message: False) == 0  # the router dealt with it
    print("Automation schedules, router interval, consent binding and held pushes: PASS")


if __name__ == "__main__":
    main()
