"""Contract checks for hosted Tasks run by a hosting computer."""

from __future__ import annotations

import tempfile
from pathlib import Path

from oc_app.bootstrap.storage import storage_runtime
from oc_app.modules.work.adapters import ObjectDbLeaseRepository, ObjectDbWorkStore
from oc_app.modules.work.application import WorkApplication, WorkLeaseApplication
from oc_app.modules.work.domain import LeaseConflict
from oc_app.modules.work.policies.task_lease import LeaseSettings, reachability
from oc_app.tests.check_work_leases import Attention, Clock, Identity
from oc_app.tests.content_fixture import content_fixture

MACHINE = "machine://build-01"
OTHER = "machine://build-02"
ANY_AGENT = {
    "state": "no_team_required", "assignments": [], "alternatives": [],
    "rationale": "Any Agent serving this Project may claim the Task.", "capability_gaps": [],
}


def _unattended(work, title, **values):
    return work.create_task(
        title, project="demo", execution_mode="automatic", allocation=ANY_AGENT,
        acceptance=[f"{title} is verified"], unattended=True, **values,
    )["task"]


def _refused(call, fragment: str) -> None:
    try:
        call()
    except ValueError as error:
        assert fragment in str(error), (fragment, str(error))
    else:
        raise AssertionError(f"expected a refusal containing {fragment!r}")


def check() -> None:
    with (tempfile.TemporaryDirectory(prefix="oc-work-hosting-") as directory,
          content_fixture(directory) as content):
        runtime = storage_runtime(Path(directory) / "oc.db")
        runtime.initialize()
        clock, identity, attention = Clock(), Identity(), Attention()
        work = WorkApplication(
            ObjectDbWorkStore(factory=runtime.relational), actor=identity.actor,
            project_lookup=lambda slug: {"slug": slug}, context_storage=content.tasks,
        )
        leases = WorkLeaseApplication(
            work, ObjectDbLeaseRepository(factory=runtime.relational),
            actor=identity.actor, clock=clock, credential=identity.credential,
            settings=LeaseSettings(ttl_seconds=600), attention=attention,
            project_slugs=lambda: ("demo",),
        )

        # --- Task fields -------------------------------------------------------
        anywhere = _unattended(work, "Refactor parser")
        assert anywhere["execution"]["unattended"] is True
        assert anywhere["execution"]["machine"] is None and anywhere["execution"]["agent"] is None
        assert anywhere["execution"]["materials_committed"]
        assert work.get_task(anywhere["id"])["status"] == "ready"
        pinned = _unattended(work, "Run nightly checks", machine=MACHINE.upper())
        assert pinned["execution"]["machine"] == MACHINE
        plain = work.create_task("Write notes", project="demo")["task"]
        assert plain["execution"]["unattended"] is False and plain["execution"]["machine"] is None
        _refused(lambda: work.create_task("x", project="demo", unattended=True), "requires an automatic")
        _refused(lambda: work.create_task("x", project="demo", execution_mode="automatic",
                                          allocation=ANY_AGENT, machine=MACHINE),
                 "only be chosen for a hosted Task")
        _refused(lambda: _unattended(work, "x", machine="build-01"), "machine://")
        _refused(lambda: work.create_task("x", project="demo", execution_mode="automatic",
                                          allocation=ANY_AGENT, unattended="yes"),
                 "true or false")
        _refused(lambda: _unattended(work, "x", agent="Not An Agent"), "short lowercase id")
        codex_only = _unattended(work, "Review with Codex", machine=MACHINE, agent="codex")
        assert codex_only["execution"]["agent"] == "codex"
        moved = work.update_task(pinned["id"], machine=OTHER)["task"]
        assert moved["execution"]["machine"] == OTHER
        moved = work.update_task(pinned["id"], machine=MACHINE)["task"]
        assert moved["execution"]["machine"] == MACHINE

        # --- Registration ------------------------------------------------------
        identity.use("alice", "oc-hand-build-01-hosting")
        _refused(lambda: leases.register_agent("claude", "hosted"), "needs a machine")
        _refused(lambda: leases.register_agent("claude", "session", machine=MACHINE),
                 "only by a hosting computer")
        registered = leases.register_agent(
            "claude", "hosted", machine=MACHINE, machine_label="build-01",
            capacity=2, version="0.1.0", projects=["demo"],
        )["agent"]
        assert registered["wake_level"] == "hosted" and registered["machine"] == MACHINE

        # --- Claiming ----------------------------------------------------------
        # An ordinary Agent never sees unattended Tasks.
        identity.use("alice", "oc-hand-laptop")
        ordinary = leases.next_task("claude")
        assert ordinary["work"] is None
        assert {row["reason"] for row in ordinary["skipped"]} == {"runs on a hosting computer"}
        _refused(lambda: leases.claim_task(anywhere["id"], "claude"),
                 "runs on a hosting computer")

        # Autopilot on another machine gets only the Task without a machine.
        identity.use("alice", "oc-hand-build-02-hosting")
        other = leases.next_task("claude", machine=OTHER, slot=0)["work"]
        assert other["task"]["id"] == anywhere["id"]
        assert leases.next_task("claude", machine=OTHER, slot=1)["work"] is None

        # Autopilot on the named machine gets the pinned Task; slots hold separately.
        identity.use("alice", "oc-hand-build-01-hosting")
        mine = leases.next_task("claude", machine=MACHINE, slot=0)["work"]
        assert mine["task"]["id"] == pinned["id"]
        assert leases.next_task("claude", machine=MACHINE, slot=0)["reason"] == "busy"
        assert leases.next_task("claude", machine=MACHINE, slot=1)["reason"] == "none"
        # The Codex-only Task waits for Codex on this machine.
        codex = leases.next_task("codex", machine=MACHINE, slot=1)["work"]
        assert codex["task"]["id"] == codex_only["id"]
        _refused(lambda: leases.next_task("claude", machine=MACHINE, slot=8), "slot")

        # --- check-lease ---------------------------------------------------------
        token = mine["lease"]["token"]
        before = leases.task_lease(pinned["id"])
        events = len(before["timeline"])
        holder = before["lease"]["holder"]
        assert holder["machine"] == MACHINE and holder["slot"] == 0
        assert holder["machine_label"] == "build-01"
        state = leases.check_lease(token)
        assert state["ok"] and state["state"] == "active" and not state["answer_pending"]
        assert state["control"]["desired"] == "continue" and state["task_status"] == "running"
        expires = state["expires_at"]
        clock.advance(400)  # past the report interval: renewed without a timeline entry
        renewed = leases.check_lease(token)
        assert renewed["expires_at"] > expires
        assert len(leases.task_lease(pinned["id"])["timeline"]) == events

        # A steer and an answer are visible to Autopilot at once.
        leases.control_task(pinned["id"], "steer", note="Skip the flaky suite")
        steered = leases.check_lease(token)
        assert steered["control"]["note"] == "Skip the flaky suite"
        assert steered["control"]["revision"] == 1
        leases.ask_human(token, "Which branch?", options=["main", "next"])
        waiting = leases.check_lease(token)
        assert waiting["state"] == "waiting_human" and waiting["question"]["text"] == "Which branch?"
        leases.answer_question(pinned["id"], "main")
        answered = leases.check_lease(token)
        assert answered["state"] == "active" and answered["answer_pending"]
        runtime = {"session_ref": "hs_0123456789abcdef01234567", "state": "running",
                   "activity": "editing parser.py", "round": 2, "restart_count": 0}
        assert leases.report_progress(token, "Read the answer", session=runtime)["answer"]["text"] == "main"
        assert not leases.check_lease(token)["answer_pending"]
        # Work keeps only a bounded runtime projection. Automation controls
        # the exact current Session; Agent history is a different resource.
        live = leases.dispatch_status()
        [session] = [row for row in live["sessions"] if row["session_ref"] == runtime["session_ref"]]
        assert session["state"] == "running" and session["task_id"] == str(pinned["id"])
        assert session["activity"] == "editing parser.py" and session["round"] == 2
        executor = next(row for row in live["executors"]
                        if row["machine"] == MACHINE and row["agent"] == "claude")
        assert executor["kind"] == "hosted" and executor["capacity"] == 2
        machine = next(row for row in live["machines"] if row["machine"] == MACHINE)
        assert executor["active"] == len(machine["held"]), (executor, machine)
        paused_session = leases.control_session(runtime["session_ref"], "pause",
                                                expected_control_revision=1)
        assert paused_session["lease"]["control"]["desired"] == "pause"
        try:
            leases.control_session(runtime["session_ref"], "resume",
                                   expected_control_revision=1)
        except LeaseConflict:
            pass
        else:
            raise AssertionError("a stale Session control overwrote a newer direction")
        leases.control_session(runtime["session_ref"], "resume", expected_control_revision=2)
        _refused(lambda: leases.check_lease(token, session={**runtime, "transcript": "secret"}),
                 "unsupported fields")
        # A permission question has fixed answers and carries the tool it is about.
        leases.ask_human(token, "Run npm install?", kind="permission",
                         tool={"kind": "execute", "title": "npm install"})
        asked = leases.check_lease(token)["question"]
        assert asked["kind"] == "permission" and asked["tool"]["kind"] == "execute"
        assert asked["options"] == ["allow_once", "allow_always", "reject"]
        _refused(lambda: leases.answer_question(pinned["id"], "sure"), "allow_once")
        leases.answer_question(pinned["id"], "allow_once")
        assert leases.report_progress(token, "Ran it")["answer"]["text"] == "allow_once"
        _refused(lambda: leases.ask_human(token, "x", kind="other"), "kind must be")

        # A stop ends the hold; the next check says so.
        leases.control_task(pinned["id"], "stop", note="Not needed")
        stopped = leases.check_lease(token)
        assert stopped["ok"] is False and stopped["ended"] and stopped["state"] == "revoked"

        # --- Machines view -------------------------------------------------------
        status = leases.dispatch_status()
        machines = {row["machine"]: row for row in status["machines"]}
        assert set(machines) == {MACHINE}, machines
        build = machines[MACHINE]
        assert build["online"] and build["capacity"] == 2 and build["agents"] == ["claude"]
        assert build["projects"] == ["demo"] and build["version"] == "0.1.0"
        assert "schedules" not in build
        assert [row["agent"] for row in build["held"]] == ["codex"]
        hosted_agent = next(row for row in status["agents"] if row.get("machine") == MACHINE)
        assert hosted_agent["state"] == "on_call"
        clock.advance(600)
        quiet = {row["machine"]: row for row in leases.dispatch_status()["machines"]}
        assert quiet[MACHINE]["online"] is False

        # The other machine's Autopilot went quiet for longer than the lease: it expired
        # and its Task is offered again.
        identity.use("alice", "oc-hand-build-02-hosting")
        expired = leases.check_lease(other["lease"]["token"])
        assert expired["ok"] is False and expired["state"] == "expired"
        assert work.get_task(anywhere["id"])["status"] == "ready"
        # Only an Autopilot that is online takes work by itself.
        hosted = {"wake_level": "hosted", "last_seen_at": clock()}
        assert reachability(hosted, now=clock(), online=True)["state"] == "on_call"
        assert reachability(hosted, now=clock(), online=False)["state"] == "needs_reminder"
        assert reachability({"wake_level": "heartbeat"}, now=clock(), online=True)["state"] == "needs_reminder"

        # Switching an unattended Task to manual clears its runner.
        manual = work.update_task(anywhere["id"], execution_mode="manual")["task"]
        assert manual["execution"]["unattended"] is False and manual["execution"]["machine"] is None

        # Removing a machine forgets its presence and names the credentials to revoke.
        identity.use("alice", "oc-hand-build-01-hosting")
        removed = leases.forget_machine(MACHINE)
        # Claude and Codex share the one machine credential: two rows, one label.
        assert removed["removed"] == 2 and removed["credential_labels"] == ["build-01-hosting"]
        assert leases.dispatch_status()["machines"] == []
        try:
            leases.forget_machine(MACHINE)
        except KeyError:
            pass
        else:
            raise AssertionError("a machine was removed twice")

    print("Work hosting: Task fields, machine, Agent and slot claims, check-lease, machines and removal pass")


if __name__ == "__main__":
    check()
