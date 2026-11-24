#!/usr/bin/env python3
"""Automation: the router seat, its definition, decisions and who an item waits for."""

import ast
from pathlib import Path
from tempfile import TemporaryDirectory

from oc_app.modules.automation.router import (
    AutomationActor, AutomationApplication, AutomationConflict, SqlAutomationRepository,
)
from oc_app.modules.automation.router.domain import DAILY_WORK_LIMIT, default_definition
from oc_app.modules.automation.inbox import (
    BoundMessageSink, MessageActor, MessageApplication, ObjectDbMessageRepository,
)
from oc_app.modules.automation.inbox.domain import is_external, module_of
from oc_app.platform.resource_changes import ChangePublisher


class Work:
    def __init__(self) -> None:
        self.tasks: dict[str, dict] = {}

    def create_task(self, title, **fields):
        identity = str(len(self.tasks) + 1)
        self.tasks[identity] = {"id": identity, "title": title, "status": "todo", **fields}
        return {"task": self.tasks[identity]}

    def update_task(self, task_id, **fields):
        self.tasks[str(task_id)].update(fields)
        return {"task": self.tasks[str(task_id)]}

    def archive_task(self, task_id, **_fields):
        self.tasks[str(task_id)]["status"] = "archived"
        return {"task": self.tasks[str(task_id)]}

    def get_task(self, task_id, **_fields):
        return self.tasks[str(task_id)]


class Leases:
    def __init__(self) -> None:
        self.answers: list[tuple] = []
        self.controls: list[tuple] = []
        self.held: list[dict] = []

    def dispatch_status(self, project=None):
        return {"held": self.held, "projects": [{"project": "site", "waiting": 2,
                                                 "oldest_waiting_task": "work://task/9"}],
                "agents": [{"client_id": "oc-hand-claude", "label": "Claude Code",
                            "agent": "claude", "last_seen_at": "2026-11-13T09:00:00Z"}],
                "settings": {"report_every_seconds": 300}}

    def answer_question(self, task_id, answer, **fields):
        self.answers.append((task_id, answer, fields))
        return {"ok": True, "lease": {"task_id": task_id}}

    def control_task(self, task_id, action, **fields):
        self.controls.append((task_id, action, fields))
        return {"ok": True, "lease": {"task_id": task_id}}


AUTOMATION = Path(__file__).resolve().parents[1] / "modules" / "automation"
#: Component -> the other components whose ``api`` it may import. Every
#: component may import the module api (``automation.api``); no component may
#: import ``assembly`` or the package root, and ``automation.api`` imports
#: nothing under ``oc_app.modules`` except itself.
COMPONENT_IMPORTS: dict[str, frozenset[str]] = {
    "inbox": frozenset(),
    # The Router reads the Inbox through callables injected by ``assembly``;
    # its RouterWakeGate implements Delivery's WakeGate port.
    "router": frozenset({"delivery"}),
    "delivery": frozenset(),
    # Sources writes its event notice through api.producer like any producer.
    "sources": frozenset(),
    # Reports checks result refs through a closure ``assembly`` injects.
    "reports": frozenset(),
    # Schedules make Tasks and Messages through ports ``assembly`` injects; the
    # Router reaches Schedules the same way, so neither imports the other.
    "schedules": frozenset(),
}


def _imported(path: Path, root: Path) -> list[tuple[int, str]]:
    package = ["oc_app", "modules", "automation", *path.relative_to(root).parent.parts]
    found = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found.extend((node.lineno, alias.name) for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = package[:len(package) - node.level + 1]
                name = ".".join([*base, *(node.module.split(".") if node.module else ())])
            else:
                name = node.module or ""
            found.append((node.lineno, name))
    return found


def import_direction_errors(root: Path = AUTOMATION) -> list[str]:
    errors = []
    for path in sorted(root.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        relative = path.relative_to(root)
        top = relative.parts[0] if len(relative.parts) > 1 else relative.stem
        for line, name in _imported(path, root):
            parts = name.split(".")
            if parts[:2] != ["oc_app", "modules"]:
                continue
            own = parts[:3] == ["oc_app", "modules", "automation"]
            target = parts[3:]
            label = f"automation/{relative}:{line}: {name}"
            if top == "api":
                if not (own and target[:1] == ["api"]):
                    errors.append(f"{label} (automation.api must stay a leaf)")
            elif top in COMPONENT_IMPORTS and own:
                if not target:
                    errors.append(f"{label} (a component imports the package root)")
                elif target[0] in {top, "api"}:
                    continue
                elif target[0] in COMPONENT_IMPORTS[top] and target[1:2] == ["api"]:
                    continue
                else:
                    errors.append(f"{label} (component {top!r} may not import it)")
    return errors


def check_import_direction() -> None:
    errors = import_direction_errors()
    assert not errors, "\n".join(errors)
    # The rule is live: a component importing another's internals is caught.
    with TemporaryDirectory() as directory:
        fake = Path(directory) / "automation"
        (fake / "inbox" / "application").mkdir(parents=True)
        (fake / "api").mkdir()
        (fake / "inbox" / "application" / "bad.py").write_text(
            "from oc_app.modules.automation.assembly import Automation\n", encoding="utf-8")
        (fake / "api" / "bad.py").write_text(
            "from oc_app.modules.work.api import WorkActor\n", encoding="utf-8")
        found = import_direction_errors(fake)
        assert len(found) == 2, found


def refused(call, error=PermissionError) -> None:
    try:
        call()
    except error:
        return
    raise AssertionError(f"{call} was not refused with {error.__name__}")


def main() -> None:
    check_import_direction()
    with TemporaryDirectory(prefix="oc-automation-") as directory:
        path = Path(directory) / "object.db"
        from oc_app.bootstrap.storage import storage_runtime
        storage_runtime(path).initialize()
        now = {"value": "2026-11-13T10:00:00Z"}
        who = {"value": AutomationActor("carter")}
        clock = lambda: now["value"]
        messages = MessageApplication(
            ObjectDbMessageRepository(path), actor=lambda: MessageActor("carter"),
            clock=clock, principal_exists=lambda ref: True,
        )
        work, leases = Work(), Leases()
        publisher = ChangePublisher()
        app = AutomationApplication(
            repository=SqlAutomationRepository(path), messages=messages, work=work,
            leases=leases, actor=lambda: who["value"], clock=clock, module_of=module_of,
            external=is_external,
            readers={"work": lambda ref, budget: {"summary": {"title": "t"}, "related": []}},
            connections=lambda: [{"client_id": "oc-hand-muse", "label": "Muse", "agent": "muse"}],
            changes=publisher,
        )
        person = AutomationActor("carter")
        router = AutomationActor("carter", client_id="oc-hand-muse", label="Muse", kind="agent")
        worker = AutomationActor("carter", client_id="oc-hand-claude", label="Claude", kind="agent")

        def sink(producer):
            return BoundMessageSink(messages, producer, lambda: "principal://carter")

        # ---- nothing is set: every item that needs attention waits for the person
        waiting = sink("work.dispatch").publish(
            source_event_key="waiting:l1:q1", message_type="work.lease.waiting",
            summary="Task #7 的执行正在等你回答", subject_refs=("work://task/7",),
            occurred_at="2026-11-13T09:59:00Z",
        )["message"]
        sink("work.dispatch").publish(
            source_event_key="completed:l0", message_type="work.lease.completed",
            summary="Task #6 已由 Agent 完成", subject_refs=("work://task/6",),
            occurred_at="2026-11-13T09:58:00Z",
        )
        change = sink("project.changes").publish(
            source_event_key="change:site:1", message_type="project.change",
            summary="项目 site 有改动", subject_refs=("project://site",),
            occurred_at="2026-11-13T09:57:00Z",
        )["message"]
        overview = app.overview()
        assert overview["health"] == "none" and overview["seat"] is None
        assert overview["definition"] == default_definition("carter")
        assert overview["counts"] == {"you": 1, "router": 0, "work": 0, "unseen": 2}
        assert [row["client_id"] for row in overview["candidates"]] == [
            "oc-hand-claude", "oc-hand-muse"]
        attention = app.attention()
        assert attention["waiting"] == 1 and attention["items"][0]["message"]["ref"] == waiting["ref"]
        assert attention["items"][0]["type"]["id"] == "waiting"
        assert attention["modules"]["work"] == {"waiting": 1, "unseen": 1}
        assert attention["modules"]["project"] == {"waiting": 0, "unseen": 1}

        # ---- looking at the project clears its dot, and only its dot
        assert app.mark_seen("project://site")["marked"] == 1
        assert app.attention()["modules"]["project"] == {"waiting": 0, "unseen": 0}
        assert messages.get_message(change["ref"])["message"]["state"] == "resolved"
        assert app.mark_seen("project://site")["changed"] is False

        # ---- only a person names the router; only that connection may act as it
        who["value"] = worker
        refused(lambda: app.set_seat("oc-hand-claude"))
        refused(app.check_in)
        who["value"] = person
        seat = app.set_seat("oc-hand-muse", label="Muse", agent="muse")["seat"]
        assert seat["state"] == "on" and seat["last_check_in_at"] is None
        assert app.overview()["health"] == "waiting"
        who["value"] = worker
        refused(app.inbox)
        who["value"] = person
        refused(app.inbox)

        # ---- a router that has not checked in holds nothing back from the person
        fresh = sink("operations.health").publish(
            source_event_key="red:db", message_type="operations.component.red",
            summary="db 的运行健康检查为红", subject_refs=("operations://component/db",),
            occurred_at="2026-11-13T10:00:00Z",
        )["message"]
        assert app.attention()["waiting"] == 2
        who["value"] = router
        checked = app.check_in()
        assert checked["definition_version"] == 0 and checked["autonomy"] == "relay"
        # Urgent items never wait for the router; the fresh high one does.
        assert checked["counts"]["router"] == 1 and checked["counts"]["you"] == 1
        box = app.inbox()
        assert [item["message_ref"] for item in box["items"]] == [fresh["ref"]]
        assert box["items"][0]["suggested_type"] == "alert" and not box["items"][0]["from_outside"]

        # ---- decisions are recorded with who made them and under which version
        refused(lambda: app.decide([{"message_ref": fresh["ref"], "outcome": "relay",
                                     "type": "nope"}]), ValueError)
        refused(lambda: app.decide([{"message_ref": fresh["ref"], "outcome": "open_work"}]),
                ValueError)
        recorded = app.decide([{"message_ref": fresh["ref"], "outcome": "relay",
                                "type": "alert", "note": "已告诉你数据库变红"}])
        assert recorded["recorded"] == 1
        detail = app.get_message(fresh["ref"])
        assert detail["waiting_on"] == "you" and detail["decisions"][0]["actor"] == {
            "kind": "router", "client_id": "oc-hand-muse", "label": "Muse"}
        assert detail["decisions"][0]["definition_version"] == 0
        assert app.inbox()["items"] == []

        # ---- the grace time: an unhandled item returns to the person
        late = sink("work.dispatch").publish(
            source_event_key="blocked:l2", message_type="work.lease.blocked",
            summary="Task #8 的执行已阻塞", subject_refs=("work://task/8",),
            occurred_at="2026-11-13T10:00:00Z",
        )["message"]
        assert app.get_message(late["ref"])["waiting_on"] == "router"
        now["value"] = "2026-11-13T10:11:00Z"
        assert app.get_message(late["ref"])["waiting_on"] == "you"
        # ---- and so does everything once the router stops checking in
        now["value"] = "2026-11-13T10:45:00Z"
        who["value"] = person
        assert app.overview()["health"] == "absent"
        now["value"] = "2026-11-13T10:46:00Z"

        # ---- opening work: explicit needs the person's words, inferred is refused
        who["value"] = router
        app.check_in()
        refused(lambda: app.open_work("补上英文版", acceptance=["英文页可访问"],
                                      strength="inferred"))
        refused(lambda: app.open_work("补上英文版", acceptance=["英文页可访问"]), ValueError)
        refused(lambda: app.open_work("补上英文版", quote="把英文版补上"), ValueError)
        opened = app.open_work("补上英文版", brief="官网首页", acceptance=["英文页可访问"],
                               project="site", quote="把官网首页的英文版补上")
        task = work.tasks[opened["task_id"]]
        assert task["execution_mode"] == "automatic" and not opened["waits_for_person"]
        assert task["allocation"] == {"state": "no_team_required"} and task["project"] == "site"
        origin = app.task_origin(opened["task_ref"])["decisions"]
        assert origin[0]["strength"] == "explicit" and origin[0]["quote"] == "把官网首页的英文版补上"

        # ---- work that began with outside content waits for the person in OC
        outside = sink("information.ingress").publish(
            source_event_key="event:e1", message_type="information.event.received",
            summary="飞书：请帮忙改一下价格页", subject_refs=("information://event/e1",),
            occurred_at="2026-11-13T10:46:00Z",
        )["message"]
        held = app.open_work("改价格页", acceptance=["价格页已更新"], message_ref=outside["ref"],
                             quote="好，改吧")
        assert held["waits_for_person"] and work.tasks[held["task_id"]]["execution_mode"] == "manual"
        assert app.get_message(outside["ref"])["waiting_on"] == "you"
        refused(lambda: app.confirm_work(held["decision_id"]))
        who["value"] = person
        confirmed = app.confirm_work(held["decision_id"])["decision"]
        assert confirmed["confirm"] == "confirmed"
        assert work.tasks[held["task_id"]]["execution_mode"] == "automatic"
        assert app.get_message(outside["ref"])["waiting_on"] == "work"
        work.tasks[held["task_id"]]["status"] = "done"
        assert app.get_message(outside["ref"])["waiting_on"] == "done"

        # ---- the definition: versions, conflicts, and the autonomy gate
        refused(lambda: app.save_definition(3, talk="x"), AutomationConflict)
        types = [dict(row) for row in app.get_definition()["definition"]["types"]]
        next(row for row in types if row["id"] == "external")["handling"] = "auto"
        saved = app.save_definition(0, direction="本周：官网", talk="短一点", autonomy="auto",
                                    types=types)["definition"]
        assert saved["version"] == 1 and saved["previous"] is None
        assert app.save_definition(1, direction="本周：官网", talk="短一点", autonomy="auto",
                                   types=types)["changed"] is False
        trimmed = [row for row in types if row["id"] != "unclassified"]
        assert app.save_definition(1, autonomy="auto", types=trimmed)["definition"]["types"][-1][
            "id"] == "unclassified"
        assert [row["version"] for row in app.list_definitions()["definitions"]] == [2, 1]
        restored = app.restore_definition(1)["definition"]
        assert restored["version"] == 3 and restored["direction"] == "本周：官网"
        who["value"] = router
        refused(lambda: app.save_definition(3, talk="我自己改"))
        assert app.definition_for_router()["autonomy"] == "auto"
        second = sink("information.ingress").publish(
            source_event_key="event:e2", message_type="information.event.received",
            summary="RSS：竞品发布", subject_refs=("information://event/e2",),
            occurred_at="2026-11-13T10:46:00Z",
        )["message"]
        auto = app.open_work("看一下竞品发布", acceptance=["写一段结论"], message_ref=second["ref"],
                             strength="inferred")
        assert not auto["waits_for_person"]

        # ---- relaying an answer and controlling a task need the person's words
        refused(lambda: app.relay_answer("work://task/7", "要", ""), ValueError)
        app.relay_answer("work://task/7", "导航也要翻译", "要", question_id="q1")
        assert leases.answers == [("7", "导航也要翻译", {"question_id": "q1"})]
        app.control("#7", "pause", note="先停一下", quote="先停一下")
        assert leases.controls == [("7", "pause", {"note": "先停一下"})]
        assert [row["outcome"] for row in app.task_origin("work://task/7")["decisions"]] == [
            "attach", "attach"]

        # ---- status: a deterministic stalled flag, and recall follows references
        leases.held = [{"task_id": 7, "project": "site", "state": "active",
                        "holder": {"label": "Claude Code"},
                        "question": None, "last_progress": {"summary": "在改导航",
                                                           "at": "2026-11-13T10:00:00Z"},
                        "created_at": "2026-11-13T09:00:00Z"}]
        status = app.status()
        assert status["running"][0]["stalled"] and status["running"][0]["task_ref"] == "work://task/7"
        assert status["waiting_for_agents"] == [{"project": "site", "tasks": 2,
                                                  "oldest": "work://task/9"}]
        recalled = app.recall(waiting["ref"])
        assert recalled["related"] == ["work://task/7"]
        assert outside["ref"] in app.recall(held["task_ref"])["related"]
        refused(lambda: app.recall("unknown://x"), ValueError)

        # ---- pause: the router gets nothing and may open nothing; removal ends it
        who["value"] = person
        assert app.set_seat_state("paused")["seat"]["state"] == "paused"
        who["value"] = router
        assert app.inbox() == {"ok": True, "paused": True, "items": [], "remaining": 0}
        refused(lambda: app.open_work("x", acceptance=["y"], quote="z"))
        who["value"] = person
        app.set_seat_state("on")
        # A new binding starts unheard-from even if another Agent sat there before.
        assert app.set_seat("oc-hand-claude")["seat"]["last_check_in_at"] is None
        who["value"] = router
        refused(app.check_in)
        who["value"] = person
        assert app.remove_seat()["changed"] and app.overview()["health"] == "none"

        # ---- one ring per watch: no second wake before the router checks in
        from oc_app.modules.automation.router import RouterWakeGate
        rings: list[str] = []

        def ring(message):
            rings.append(message["message_id"])
            return {"attempted": 1, "accepted": 1, "deliveries": []}
        gate = RouterWakeGate(ring, app.repository, clock)
        note = {"recipient_ref": "principal://carter", "message_id": "m1"}
        assert gate.publish(note)["accepted"] == 1          # no router: always delivered
        app.set_seat("oc-hand-muse")
        assert gate.publish({**note, "message_id": "m2"})["accepted"] == 1
        assert gate.publish({**note, "message_id": "m3"}).get("coalesced") is True
        who["value"] = router
        now["value"] = "2026-11-13T10:47:00Z"
        app.check_in()
        now["value"] = "2026-11-13T10:48:00Z"
        assert gate.publish({**note, "message_id": "m4"})["accepted"] == 1
        assert rings == ["m1", "m2", "m4"]
        who["value"] = person

        # ---- the daily limit holds
        app.set_seat("oc-hand-muse")
        who["value"] = router
        app.check_in()
        for index in range(DAILY_WORK_LIMIT - 3):
            app.open_work(f"任务 {index}", acceptance=["完成"], quote="做吧")
        refused(lambda: app.open_work("再来一个", acceptance=["完成"], quote="做吧"))
        assert publisher._ordinal > 0
        publisher.close()
    print("Automation checks: PASS")


if __name__ == "__main__":
    main()
