"""Contract checks for Autopilot Tasks run by OC Autopilot (ADR 0155)."""

from __future__ import annotations

import tempfile
from pathlib import Path

from oc_app.bootstrap.storage import storage_runtime
from oc_app.modules.work.adapters import ObjectDbLeaseRepository, ObjectDbWorkStore
from oc_app.modules.work.application import WorkApplication, WorkLeaseApplication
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
    with (tempfile.TemporaryDirectory(prefix="oc-work-autopilot-") as directory,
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
                 "only be chosen for an Autopilot Task")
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
        identity.use("alice", "oc-hand-build-01-autopilot")
        _refused(lambda: leases.register_agent("claude", "resident"), "needs a machine")
        _refused(lambda: leases.register_agent("claude", "session", machine=MACHINE),
                 "only by OC Autopilot")
        registered = leases.register_agent(
            "claude", "resident", machine=MACHINE, machine_label="build-01",
            capacity=2, version="0.1.0", projects=["demo"],
            schedules=[{"id": "nightly", "project": "demo", "title": "Nightly checks",
                        "every": "daily 02:00"}],
        )["agent"]
        assert registered["wake_level"] == "resident" and registered["machine"] == MACHINE

        # --- Claiming ----------------------------------------------------------
        # An ordinary Agent never sees unattended Tasks.
        identity.use("alice", "oc-hand-laptop")
        ordinary = leases.next_task("claude")
        assert ordinary["work"] is None
        assert {row["reason"] for row in ordinary["skipped"]} == {"runs on OC Autopilot"}
        _refused(lambda: leases.claim_task(anywhere["id"], "claude"),
                 "runs on OC Autopilot")

        # Autopilot on another machine gets only the Task without a machine.
        identity.use("alice", "oc-hand-build-02-autopilot")
        other = leases.next_task("claude", machine=OTHER, slot=0)["work"]
        assert other["task"]["id"] == anywhere["id"]
        assert leases.next_task("claude", machine=OTHER, slot=1)["work"] is None

        # Autopilot on the named machine gets the pinned Task; slots hold separately.
        identity.use("alice", "oc-hand-build-01-autopilot")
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
        assert leases.report_progress(token, "Read the answer")["answer"]["text"] == "main"
        assert not leases.check_lease(token)["answer_pending"]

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
        assert build["schedules"][0]["id"] == "nightly"
        assert [row["agent"] for row in build["held"]] == ["codex"]
        autopilot_agent = next(row for row in status["agents"] if row.get("machine") == MACHINE)
        assert autopilot_agent["state"] == "on_call"
        clock.advance(600)
        quiet = {row["machine"]: row for row in leases.dispatch_status()["machines"]}
        assert quiet[MACHINE]["online"] is False

        # The other machine's Autopilot went quiet for longer than the lease: it expired
        # and its Task is offered again.
        identity.use("alice", "oc-hand-build-02-autopilot")
        expired = leases.check_lease(other["lease"]["token"])
        assert expired["ok"] is False and expired["state"] == "expired"
        assert work.get_task(anywhere["id"])["status"] == "ready"
        # Only an Autopilot that is online takes work by itself.
        resident = {"wake_level": "resident", "last_seen_at": clock()}
        assert reachability(resident, now=clock(), online=True)["state"] == "on_call"
        assert reachability(resident, now=clock(), online=False)["state"] == "needs_reminder"
        assert reachability({"wake_level": "heartbeat"}, now=clock(), online=True)["state"] == "needs_reminder"

        # Switching an unattended Task to manual clears its runner.
        manual = work.update_task(anywhere["id"], execution_mode="manual")["task"]
        assert manual["execution"]["unattended"] is False and manual["execution"]["machine"] is None

        # Removing a machine forgets its presence and names the credentials to revoke.
        identity.use("alice", "oc-hand-build-01-autopilot")
        removed = leases.forget_machine(MACHINE)
        # Claude and Codex share the one machine credential: two rows, one label.
        assert removed["removed"] == 2 and removed["credential_labels"] == ["build-01-autopilot"]
        assert leases.dispatch_status()["machines"] == []
        try:
            leases.forget_machine(MACHINE)
        except KeyError:
            pass
        else:
            raise AssertionError("a machine was removed twice")

    print("Work autopilot: Task fields, machine, Agent and slot claims, check-lease, machines and removal pass")


if __name__ == "__main__":
    check()
