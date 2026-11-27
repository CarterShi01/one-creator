"""Contract checks for Agents claiming, reporting on and submitting Tasks."""

from __future__ import annotations

import sqlite3
import tempfile
from contextlib import ExitStack, closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

from oc_app.bootstrap.storage import storage_runtime
from oc_app.modules.work.adapters import ObjectDbLeaseRepository, ObjectDbWorkStore
from oc_app.modules.work.application import (
    LeaseMessages, WorkActor, WorkApplication, WorkLeaseApplication,
)
from oc_app.modules.work.application.lease_messages import UNASSIGNED_SCOPE_REF
from oc_app.modules.work.domain import LeaseConflict
from oc_app.modules.work.policies.task_lease import LeaseSettings
from oc_app.tests.content_fixture import content_fixture


class Clock:
    def __init__(self) -> None:
        self.now = datetime(2026, 11, 9, 8, 0, 0, tzinfo=timezone.utc)

    def __call__(self) -> str:
        return self.now.strftime("%Y-%m-%dT%H:%M:%SZ")

    def advance(self, seconds: int) -> None:
        self.now += timedelta(seconds=seconds)


class Attention:
    """Records attention calls; ``open`` mirrors the one-open-Message rule."""

    def __init__(self) -> None:
        self.calls: list[tuple] = []
        self.open: set[tuple] = set()

    def _raise(self, kind: str, key: object, payload: object) -> dict | None:
        if (kind, key) in self.open:
            return None
        self.open.add((kind, key))
        self.calls.append((kind, key, payload))
        return {"ok": True}

    def _resolve(self, kind: str, key: object) -> int:
        if (kind, key) in self.open:
            self.open.discard((kind, key))
            self.calls.append(("resolve_" + kind, key, None))
            return 1
        return 0

    def available(self, project, *, count, at):
        return self._raise("available", project, count)

    def resolve_available(self, project, *, at):
        return self._resolve("available", project)

    def unclaimed(self, project, task, *, at):
        return self._raise("unclaimed", str(task["id"]), project)

    def resolve_unclaimed(self, task_id, *, at):
        return self._resolve("unclaimed", str(task_id))

    def waiting(self, lease, *, at):
        return self._raise("waiting", lease["lease_id"], None)

    def resolve_waiting(self, lease, *, at):
        return self._resolve("waiting", lease["lease_id"])

    def blocked(self, lease, *, reason, at):
        return self._raise("blocked", str(lease["task_id"]), reason)

    def resolve_blocked(self, task_id, *, at):
        return self._resolve("blocked", str(task_id))

    def completed(self, lease, *, at):
        self.calls.append(("completed", lease["lease_id"], None))
        return {"ok": True}

    def kinds(self) -> list[str]:
        return [call[0] for call in self.calls]


class Sink:
    """A MessageSink that keeps Messages in memory."""

    def __init__(self) -> None:
        self.rows: list[dict] = []

    def publish(self, *, source_event_key, message_type, summary, occurred_at,
                instruction="", subject_refs=(), evidence_refs=()):
        row = {"source_event_key": source_event_key, "message_type": message_type,
               "summary": summary, "instruction": instruction,
               "subject_refs": tuple(subject_refs), "state": "open"}
        self.rows.append(row)
        return {"ok": True, "created": True, "message": row}

    def resolve(self, *, source_event_key, resolved_at=""):
        for row in self.rows:
            if row["source_event_key"] == source_event_key:
                row["state"] = "resolved"
        return {"ok": True}

    def open_for(self, *, message_type, subject_ref):
        return tuple(row for row in self.rows if row["state"] == "open"
                     and row["message_type"] == message_type
                     and subject_ref in row["subject_refs"])

    def open(self, *, message_type):
        return tuple(row for row in self.rows
                     if row["state"] == "open" and row["message_type"] == message_type)


class Identity:
    """The principal and credential behind the current call."""

    def __init__(self) -> None:
        self.principal, self.client, self.founder = "alice", "oc-hand-laptop", True

    def use(self, principal: str, client: str, *, founder: bool = True) -> None:
        self.principal, self.client, self.founder = principal, client, founder

    def actor(self) -> WorkActor:
        return WorkActor(self.principal, founder=self.founder, allowed_projects=("demo",))

    def credential(self) -> dict:
        return {"client_id": self.client, "label": self.client}


def _automatic(work, title, *, project="demo", **values):
    return work.create_task(
        title, project=project, assignee="automation-operator", execution_mode="automatic",
        acceptance=[f"{title} is verified"], **values,
    )["task"]


def _publish_evidence(work, task_id) -> None:
    subject = f"work://task/{task_id}"
    work.write_context(subject, ref="findings.md", body="Done; see the diff.")
    work.write_context(subject, ref="acceptance.md", body="Verified.\n\nOC-ACCEPTANCE: PASS\n")


def _publish_outcome(work, task_id, outcome: str) -> None:
    subject = f"work://task/{task_id}"
    work.write_context(subject, ref="findings.md", body=f"Attempt concluded as {outcome}.")
    work.write_context(subject, ref="acceptance.md", body=f"Evidence recorded.\n\nOC-ACCEPTANCE: {outcome}\n")


def check() -> None:
    with (tempfile.TemporaryDirectory(prefix="oc-work-leases-") as directory,
          content_fixture(directory) as content, ExitStack() as cleanup):
        runtime = storage_runtime(Path(directory) / "oc.db")
        runtime.initialize()
        cleanup.callback(runtime.relational.close_pooled)
        clock, identity, attention = Clock(), Identity(), Attention()
        work = WorkApplication(
            ObjectDbWorkStore(factory=runtime.relational), actor=identity.actor,
            project_lookup=lambda slug: {"slug": slug}, context_storage=content.tasks,
            team=type("Team", (), {"resolve_assignment": staticmethod(
                lambda project, assignee: {"profile": {
                    "name": assignee, "hand": "pi", "compatible_harnesses": ["pi"],
                }}
            )})(),
        )
        repository = ObjectDbLeaseRepository(factory=runtime.relational)
        connected: list[dict] = []
        leases = WorkLeaseApplication(
            work, repository, actor=identity.actor, clock=clock,
            credential=identity.credential,
            settings=LeaseSettings(ttl_seconds=600, max_expiries=3, unclaimed_seconds=1800),
            attention=attention,
            agent_aliases=lambda agent: frozenset({"pi"}) if agent == "pi-coding" else frozenset(),
            project_slugs=lambda: ("demo",),
            connections=lambda: list(connected),
        )

        first = _automatic(work, "Prepare")
        second = _automatic(work, "Execute", dependencies=[first["id"]])
        assert work.get_task(first["id"])["status"] == "ready"

        # An Agent of another kind is offered nothing and is told why.
        nothing = leases.next_task("codex")
        assert nothing["work"] is None and nothing["reason"] == "none"
        assert nothing["skipped"][0]["reason"] == "another Agent kind"
        assert ("available", "demo", 1) in attention.calls

        # An alias of the required Hand may claim; the claim moves the Task.
        claimed = leases.next_task("pi-coding")["work"]
        token = claimed["lease"]["token"]
        assert claimed["task"]["id"] == first["id"] and claimed["lease"]["attempt_no"] == 1
        assert claimed["execution"]["execution_ref"] == "work/root-task-execution"
        assert claimed["execution"]["subject_ref"] == f"work://task/{first['id']}"
        assert claimed["control"]["desired"] == "continue"
        assert work.get_task(first["id"])["status"] == "running"
        assert "resolve_available" in attention.kinds()

        # Exclusivity: the same Agent is busy, another Agent finds nothing, and a
        # direct claim of the held Task fails at the store's unique constraint.
        assert leases.next_task("pi-coding")["reason"] == "busy"
        identity.use("alice", "oc-hand-desktop")
        assert leases.next_task("pi")["work"] is None
        try:
            leases.claim_task(first["id"], "pi")
        except ValueError as error:
            assert "not ready" in str(error)
        else:
            raise AssertionError("a held Task was claimed twice")
        try:
            repository.create({
                "lease_id": "wl_" + "0" * 32, "project": "demo", "task_id": first["id"],
                "state": "active", "holder": {"key": "x"}, "expires_at": clock(),
                "created_at": clock(), "updated_at": clock(),
            }, "another-hash")
        except LeaseConflict:
            pass
        else:
            raise AssertionError("two live leases were stored for one Task")

        # A token is bound to its principal.
        identity.use("mallory", "oc-hand-other")
        try:
            leases.report_progress(token, "stolen")
        except PermissionError:
            pass
        else:
            raise AssertionError("another principal used the lease token")
        identity.use("alice", "oc-hand-laptop")

        # Progress extends the lease and is recorded on the timeline.
        clock.advance(300)
        report = leases.report_progress(
            token, "Installer is starting", percent=50, expected_silence_seconds=1200,
        )
        assert report["ok"] and report["control"]["desired"] == "continue"
        assert report["expires_at"] > claimed["lease"]["expires_at"]
        assert report["report_by"] < report["expires_at"]
        view = leases.task_lease(first["id"])
        assert [event["kind"] for event in view["timeline"]] == ["claimed", "progress"]
        assert view["lease"]["last_progress"]["percent"] == 50
        assert view["lease"]["last_progress"]["expected_silence_seconds"] == 1200
        assert "token" not in str(view)
        clock.advance(1000)
        assert leases.check_lease(token)["state"] == "active"
        try:
            leases.report_progress(token, "Too long", expected_silence_seconds=3601)
        except ValueError:
            pass
        else:
            raise AssertionError("an unbounded quiet window was accepted")

        # Submitting without evidence changes nothing.
        refused = leases.submit_task(token)
        assert refused["ok"] is False and refused["missing"]
        assert work.get_task(first["id"])["status"] == "running"

        # A person redirects, pauses and resumes; the Agent confirms receipt.
        steered = leases.control_task(first["id"], "steer", note="Use the new API")
        assert steered["lease"]["control_delivered"] is False
        report = leases.report_progress(token, "Noted")
        assert report["control"] == {"desired": "continue", "note": "Use the new API",
                                     "pause_reason": "", "revision": 1}
        assert report["control_acknowledged"] is False
        acknowledged = leases.check_lease(token, control_revision=1)
        assert acknowledged["control_acknowledged"] is True
        assert leases.task_lease(first["id"])["lease"]["control_delivered"] is True
        leases.control_task(first["id"], "pause", note="Hold on")
        paused = leases.report_progress(token, "Paused")["control"]
        # The pause carries its own reason and keeps the standing direction.
        assert (paused["desired"], paused["pause_reason"], paused["note"]) == (
            "pause", "Hold on", "Use the new API")
        assert leases.submit_task(token)["reason"] == "the lease is paused"
        leases.control_task(first["id"], "resume")
        resumed = leases.report_progress(token, "Back")["control"]
        assert (resumed["desired"], resumed["pause_reason"], resumed["note"]) == (
            "continue", "", "Use the new API")
        try:
            leases.control_task(first["id"], "steer", note="late",
                                expected_control_revision=1)
        except LeaseConflict:
            pass
        else:
            raise AssertionError("a stale control revision was accepted")

        # A question parks the lease until a person answers.
        asked = leases.ask_human(token, "Ship on Friday?", options=["yes", "no"])
        assert asked["state"] == "waiting_human" and asked["control"]["desired"] == "wait"
        assert "waiting" in attention.kinds()
        assert leases.submit_task(token)["ok"] is False
        clock.advance(3600)  # Longer than the working lease; waiting does not expire it.
        assert leases.report_progress(token, "Still waiting")["control"]["desired"] == "wait"
        answered = leases.answer_question(first["id"], "yes",
                                          question_id=asked["question_id"])
        assert answered["lease"]["state"] == "active"
        assert "resolve_waiting" in attention.kinds()
        # A retried question never discards an answer the holder has not read.
        retried = leases.ask_human(token, "Ship on Friday?")
        assert retried["asked"] is False and retried["answer"]["text"] == "yes"
        report = leases.report_progress(token, "Got it")
        assert report["answer"]["text"] == "yes" and report["control"]["desired"] == "continue"
        again = leases.ask_human(token, "And announce it?")
        assert again["asked"] is True and again["state"] == "waiting_human"
        leases.answer_question(first["id"], "no")
        assert leases.report_progress(token, "Understood")["answer"]["text"] == "no"

        # With evidence the Task completes and its dependent becomes claimable.
        _publish_evidence(work, first["id"])
        done = leases.submit_task(token, "Prepared")
        assert done["ok"] and done["task"]["status"] == "done"
        assert done["unblocked"] == [f"work://task/{second['id']}"]
        assert "completed" in attention.kinds()
        ended = leases.report_progress(token, "after the end")
        assert ended["ended"] and ended["control"]["desired"] == "stop"

        # A lease that is not renewed expires; the Task is offered again with history.
        held = leases.next_task("pi")["work"]
        assert held["task"]["id"] == second["id"]
        clock.advance(601)
        identity.use("alice", "oc-hand-desktop")
        again = leases.next_task("pi")["work"]
        assert again["lease"]["attempt_no"] == 2
        assert again["earlier_attempts"][0]["state"] == "expired"
        identity.use("alice", "oc-hand-laptop")
        assert leases.report_progress(held["lease"]["token"], "late")["state"] == "expired"

        # Repeated expiry blocks the Task and asks a person to look.
        clock.advance(601)
        third = leases.next_task("pi")["work"]
        assert third["lease"]["attempt_no"] == 3
        clock.advance(601)
        assert leases.next_task("pi")["work"] is None
        assert work.get_task(second["id"])["status"] == "blocked"
        assert ("blocked", second["id"], "expired") in attention.calls
        assert leases.task_lease(second["id"])["timeline"][-1]["detail"]["exhausted"]

        # A person stops a running lease; the Agent learns on its next call.
        work.move_task(second["id"], "todo")
        running = leases.next_task("pi")["work"]
        assert running["lease"]["attempt_no"] == 4
        assert "resolve_blocked" in attention.kinds()
        leases.control_task(second["id"], "stop", note="Wrong approach")
        stopped = leases.report_progress(running["lease"]["token"], "working")
        assert stopped["ended"] and stopped["state"] == "revoked"
        assert work.get_task(second["id"])["status"] == "blocked"

        # Releasing gives the Task back to the queue.
        work.move_task(second["id"], "todo")
        given = leases.next_task("pi")["work"]
        released = leases.release_task(given["lease"]["token"], "Missing credentials")
        assert released["task_status"] in {"todo", "ready"}
        assert work.get_task(second["id"])["status"] == "ready"

        # Pausing dispatch stops handing out work, per project and everywhere.
        leases.set_dispatch_pause(True, project="demo", note="Release freeze")
        assert leases.next_task("pi")["work"] is None
        assert leases.dispatch_status()["projects"][0]["paused"] is True
        leases.set_dispatch_pause(False, project="demo")
        leases.set_dispatch_pause(True)
        assert leases.next_task("pi")["reason"] == "paused"
        identity.use("bob", "oc-hand-bob", founder=False)
        try:
            leases.set_dispatch_pause(False)
        except PermissionError:
            pass
        else:
            raise AssertionError("a non-owner resumed dispatch everywhere")
        identity.use("alice", "oc-hand-laptop")
        leases.set_dispatch_pause(False)

        # A Task nobody claims raises attention once it has waited long enough.
        assert leases.sweep()["unclaimed"] == 0
        clock.advance(1801)
        assert leases.sweep()["unclaimed"] == 1
        assert leases.sweep()["unclaimed"] == 0
        final = leases.next_task("pi")["work"]
        assert ("resolve_unclaimed", second["id"], None) in attention.calls

        # An Agent takes work when its person tells it to. OC keeps no way for it
        # to wake itself: a wake level an older Agent declares is read as that
        # one case, and nothing about a schedule or a probe is stored or shown.
        identity.use("alice", "oc-hand-phone")
        registered = leases.register_agent("workbuddy", "heartbeat")
        assert registered["agent"]["state"] == "needs_reminder"
        assert registered["agent"]["wake_level"] == "human"
        assert set(registered["agent"]) == {
            "registered", "agent_key", "agent", "client_id", "last_seen_at", "label",
            "projects", "state", "wake_level", "idle_seconds",
        }
        clock.advance(40)
        leases.next_task("workbuddy")
        agents = {row["agent"]: row for row in leases.dispatch_status()["agents"]}
        assert agents["workbuddy"]["state"] == "needs_reminder"
        assert agents["workbuddy"]["idle_seconds"] == 0
        for removed in ("heartbeat_minutes", "probe_pending", "last_wake_latency_seconds", "wake_detail"):
            assert removed not in agents["workbuddy"], removed
        assert not hasattr(leases, "ping_agent")
        for retired in ({"heartbeat_minutes": 30}, {"detail": "every 3 hours"}):
            try:
                leases.register_agent("workbuddy", **retired)
            except TypeError:
                pass
            else:
                raise AssertionError(f"register-agent still accepts {retired}")
        try:
            leases.next_task("workbuddy", wake="heartbeat")
        except TypeError:
            pass
        else:
            raise AssertionError("next-task still accepts a wake level")

        # An Agent the person authorized over MCP is on the roster at once,
        # before it has declared anything about itself.  What it has not said
        # is unknown, not guessed; it is derived, so it disappears with its
        # authorization.
        before = len(leases.dispatch_status()["agents"])
        connected.append({"client_id": "oc_client_new", "label": "Claude Code",
                          "client_name": "Claude Code", "connected_at": clock(), "last_seen_at": None})
        # The connection that already registered is not listed twice.
        connected.append({"client_id": "oc-hand-phone", "label": "Phone", "connected_at": clock()})
        connected.append({"client_id": "oc-hand-laptop", "label": "Codex on laptop",
                          "client_name": "Codex", "connected_at": clock()})
        projected = next(row for row in leases.dispatch_status()["held"]
                         if row["lease_id"] == final["lease"]["lease_id"])
        assert projected["holder"]["label"] == "Codex on laptop"
        connected.append({"client_id": "oc_client_odd", "label": "Some tool", "client_name": "Some tool",
                          "connected_at": clock()})
        roster = leases.dispatch_status()["agents"]
        assert len(roster) == before + 2
        assert next(row for row in roster if row["client_id"] == "oc_client_odd")["agent"] == "unknown"
        connected.pop()
        roster = leases.dispatch_status()["agents"]
        fresh = next(row for row in roster if row["client_id"] == "oc_client_new")
        assert fresh["registered"] is False and fresh["label"] == "Claude Code"
        # Its kind comes from the client name it registered under (05-F9).
        assert fresh["agent"] == "claude-code" and fresh["state"] == "needs_reminder"
        assert fresh["last_seen_at"] is None and fresh["wake_level"] == "human"
        assert all(row["registered"] is True for row in roster if row is not fresh)
        # Once it registers, its own declaration replaces the derived row.
        identity.use("alice", "oc_client_new")
        leases.register_agent("claude", "human")
        roster = leases.dispatch_status()["agents"]
        assert len(roster) == before + 1
        assert next(row for row in roster if row["client_id"] == "oc_client_new")["registered"] is True
        identity.use("alice", "oc-hand-phone")
        # A malformed row from Account never hides the Agents that did register.
        connected.append(None)  # type: ignore[arg-type]
        assert len(leases.dispatch_status()["agents"]) == before + 1
        connected.clear()

        # An Agent that declares the Projects it serves is offered only their Tasks.
        identity.use("alice", "oc-hand-studio")
        declared = leases.register_agent("codex", projects=["demo"])
        assert declared["agent"]["projects"] == ["demo"]
        try:
            leases.register_agent("codex", projects="demo")
        except ValueError:
            pass
        else:
            raise AssertionError("a project list was accepted as a string")
        identity.use("alice", "oc-hand-laptop")

        # A manual Task can be claimed by name and completes under the same gate.
        identity.use("alice", "oc-hand-laptop")
        leases.release_task(final["lease"]["token"], "Switching to the manual Task")
        manual = work.create_task("Review by hand", project="demo", acceptance=["Review is complete"])["task"]
        named = leases.claim_task(manual["id"], "codex")["work"]
        assert named["task"]["execution_mode"] == "manual"
        _publish_evidence(work, manual["id"])
        assert leases.submit_task(named["lease"]["token"])["task"]["status"] == "done"

        # Deployment-machine experiment: two independently identified Agents
        # alternate over a real three-step dependency chain.  This is kept in
        # the product equivalence suite so the protected build exercises the
        # same race, evidence and unblocking contract as source.
        identity.use("alice", "oc-hand-laptop")
        queued = leases.next_task("pi")["work"]
        assert queued["task"]["id"] == second["id"]
        _publish_evidence(work, second["id"])
        assert leases.submit_task(queued["lease"]["token"])["task"]["status"] == "done"
        chain = [_automatic(work, "Agent handoff 1")]
        chain.append(_automatic(work, "Agent handoff 2", dependencies=[chain[-1]["id"]]))
        chain.append(_automatic(work, "Agent handoff 3", dependencies=[chain[-1]["id"]]))
        holders = []
        for index, (agent, credential) in enumerate((
                ("pi", "oc-hand-agent-a"),
                ("pi-coding", "oc-hand-agent-b"),
                ("pi", "oc-hand-agent-a"))):
            identity.use("alice", credential)
            claimed_step = leases.next_task(agent)["work"]
            assert claimed_step["task"]["id"] == chain[index]["id"]
            holders.append(repository.open_for_task(chain[index]["id"])["holder"]["key"])
            # A simultaneous caller never sees or claims the held step.
            identity.use("alice", "oc-hand-racing-session")
            assert leases.next_task("pi")["work"] is None
            identity.use("alice", credential)
            _publish_evidence(work, chain[index]["id"])
            finished = leases.submit_task(claimed_step["lease"]["token"], f"Step {index + 1}")
            assert finished["task"]["status"] == "done"
        assert holders[0] == holders[2] and holders[0] != holders[1]
        assert [work.get_task(task["id"])["status"] for task in chain] == [
            "done", "done", "done"]
        identity.use("alice", "oc-hand-laptop")

        # A Task a person finishes by hand ends the lease of whoever held it.
        handmade = work.create_task("Finish by hand", project="demo", acceptance=["Work is complete"])["task"]
        holding = leases.claim_task(handmade["id"], "codex")["work"]
        _publish_evidence(work, handmade["id"])
        work.move_task(handmade["id"], "done")
        closed = leases.report_progress(holding["lease"]["token"], "still here")
        assert closed["ended"] and closed["close"]["reason"] == "task-closed"

        # ADR 0156: a Task without a Project is offered too, under the global pause only.
        loose = _automatic(work, "Loose errand", project=None)
        leases.set_dispatch_pause(True, project="demo", note="Project freeze")
        status = {row["project"]: row for row in leases.dispatch_status()["projects"]}
        assert status["demo"]["paused"] is True
        assert (status[None]["paused"], status[None]["waiting"]) == (False, 1)
        assert status[None]["oldest_waiting_task"] == f"work://task/{loose['id']}"
        only_loose = leases.dispatch_status("none")["projects"]
        assert [row["project"] for row in only_loose] == [None]
        offered = leases.next_task("pi")["work"]
        assert offered["task"]["id"] == loose["id"] and offered["task"]["project"] is None
        assert offered["execution"]["subject_ref"] == f"work://task/{loose['id']}"
        assert "project_publication_ref" not in offered["execution"]
        view = leases.task_lease(loose["id"], project="none")
        assert view["project"] is None and view["lease"]["project"] is None
        try:
            leases.task_lease(loose["id"], project="demo")
        except KeyError:
            pass
        else:
            raise AssertionError("a Task without a Project matched a Project")
        _publish_evidence(work, loose["id"])
        assert leases.submit_task(offered["lease"]["token"])["task"]["status"] == "done"
        leases.set_dispatch_pause(False, project="demo")
        named_loose = _automatic(work, "Named loose errand", project=None)
        leases.set_dispatch_pause(True)
        try:
            leases.claim_task(named_loose["id"], "pi")
        except RuntimeError as error:
            assert "paused" in str(error)
        else:
            raise AssertionError("the global pause did not govern a Task without a Project")
        assert leases.next_task("pi", "none")["reason"] == "paused"
        leases.set_dispatch_pause(False)
        claimed_loose = leases.next_task("pi", "none")["work"]
        assert claimed_loose["task"]["id"] == named_loose["id"]
        leases.release_task(claimed_loose["lease"]["token"], "Not today")
        work.archive_task(named_loose["id"])

        # The Message projection keeps one open "available" item per scope.
        sink = Sink()
        messages = LeaseMessages(sink)
        assert messages.available("demo", count=2, at=clock()) is not None
        assert messages.available("demo", count=3, at=clock()) is None
        assert "work/claim" in sink.rows[0]["instruction"]
        assert messages.resolve_available("demo", at=clock()) == 1
        lease = {"lease_id": "wl_" + "a" * 32, "project": "demo", "task_id": "7",
                 "question": {"id": "q_1", "text": "secret detail"}}
        messages.waiting(lease, at=clock())
        assert "secret detail" not in str(sink.rows)
        assert sink.rows[-1]["subject_refs"] == (
            "project://demo", "work://task/7", "task://lease/" + "wl_" + "a" * 32,
        )
        assert messages.resolve_waiting(lease, at=clock()) == 1
        assert messages.available(None, count=1, at=clock()) is not None
        assert sink.rows[-1]["subject_refs"] == (UNASSIGNED_SCOPE_REF,)
        assert messages.resolve_available(None, at=clock()) == 1
        loose_lease = {**lease, "lease_id": "wl_" + "b" * 32, "project": None}
        messages.blocked(loose_lease, reason="released", at=clock())
        assert sink.rows[-1]["subject_refs"] == (
            "work://task/7", "task://lease/" + "wl_" + "b" * 32,
        )
        assert messages.resolve_blocked("7", at=clock()) == 1

        # 02-10: dispatch-status and task-lease are read-only even when holds are
        # overdue and offers have waited past the reminder; a write catches up.
        overdue = _automatic(work, "Overdue")
        overdue_token = leases.claim_task(overdue["id"], "pi")["work"]["lease"]["token"]
        _automatic(work, "Waiting long")
        clock.advance(7200)

        def snapshot():
            with closing(sqlite3.connect(Path(directory) / "oc.db")) as connection:
                return list(connection.iterdump())
        before, calls = snapshot(), len(attention.calls)
        leases.dispatch_status()
        assert leases.task_lease(overdue["id"])["lease"] is not None
        assert snapshot() == before and len(attention.calls) == calls
        ended = leases.report_progress(overdue_token, "still here")
        assert ended["ended"] and ended["state"] == "expired"


class Proxy:
    """Stand in for a collaborator and replace a few of its operations."""

    def __init__(self, target, **overrides) -> None:
        self._target, self._overrides = target, overrides

    def __getattr__(self, name):
        if name in self._overrides:
            return self._overrides[name]
        return getattr(self._target, name)


def check_recovery_and_boundaries() -> None:
    """Failures between the lease row and the Task row, and who may do what."""

    with (tempfile.TemporaryDirectory(prefix="oc-work-leases-edge-") as directory,
          content_fixture(directory) as content, ExitStack() as cleanup):
        runtime = storage_runtime(Path(directory) / "oc.db")
        runtime.initialize()
        cleanup.callback(runtime.relational.close_pooled)
        clock, identity, attention = Clock(), Identity(), Attention()
        work = WorkApplication(
            ObjectDbWorkStore(factory=runtime.relational), actor=identity.actor,
            project_lookup=lambda slug: {"slug": slug}, context_storage=content.tasks,
            team=type("Team", (), {"resolve_assignment": staticmethod(
                lambda project, assignee: {"profile": {
                    "name": assignee, "hand": "pi", "compatible_harnesses": ["pi"],
                }}
            )})(),
        )
        repository = ObjectDbLeaseRepository(factory=runtime.relational)
        faults = {"give_back": 0, "close": 0, "revoked_access": False}

        def flaky_transition(task_id, status, **values):
            if status != "running" and faults["give_back"] > 0:
                faults["give_back"] -= 1
                raise RuntimeError("database is busy")
            return work.lease_transition(task_id, status, **values)

        def guarded_scope(project, *, write=True):
            if faults["revoked_access"]:
                raise PermissionError("project_not_found")
            return work.authorize_lease_scope(project, write=write)

        def flaky_save(lease, *, expected_revision):
            if lease["state"] == "succeeded" and faults["close"] > 0:
                faults["close"] -= 1
                raise LeaseConflict("lease changed concurrently")
            return repository.save(lease, expected_revision=expected_revision)

        leases = WorkLeaseApplication(
            Proxy(work, lease_transition=flaky_transition,
                  authorize_lease_scope=guarded_scope),
            Proxy(repository, save=flaky_save),
            actor=identity.actor, clock=clock, credential=identity.credential,
            settings=LeaseSettings(ttl_seconds=600, max_expiries=2, unclaimed_seconds=1800),
            attention=attention, project_slugs=lambda: ("demo",),
        )
        task = _automatic(work, "Recover")

        # A give-back that fails leaves a marker, and the next sweep finishes it.
        held = leases.next_task("pi")["work"]
        faults["give_back"] = 2   # the expiry itself and its immediate retry both fail
        clock.advance(601)
        assert leases.sweep()["expired"] == 1
        assert work.get_task(task["id"])["status"] == "running"
        assert len(repository.unsettled()) == 1
        leases.sweep()
        assert work.get_task(task["id"])["status"] == "ready"
        assert repository.unsettled() == []
        assert leases.report_progress(held["lease"]["token"], "late")["state"] == "expired"

        # A person's block on a held Task survives the lease ending.
        held = leases.next_task("pi")["work"]
        work.move_task(task["id"], "blocked")
        clock.advance(601)
        leases.sweep()
        assert work.get_task(task["id"])["status"] == "blocked"

        # That expiry was the second in a row, so it used up the budget of two.
        # After a person unblocks the Task, the budget starts again.
        assert leases.task_lease(task["id"])["attempts"][0]["close"]["exhausted"] is True
        work.move_task(task["id"], "todo")
        assert leases.next_task("pi")["work"] is not None
        clock.advance(601)
        leases.sweep()
        assert work.get_task(task["id"])["status"] == "ready"     # first of a new run
        assert leases.next_task("pi")["work"] is not None
        clock.advance(601)
        leases.sweep()
        assert work.get_task(task["id"])["status"] == "blocked"   # second in a row
        work.move_task(task["id"], "todo")

        # A held Task a person moved back to to-do is not advertised to others.
        held = leases.next_task("pi")["work"]
        work.move_task(task["id"], "todo")
        assert leases.dispatch_status()["projects"][0]["waiting"] == 0
        assert ("available", "demo") not in attention.open
        identity.use("alice", "oc-hand-desktop")
        assert leases.next_task("pi")["work"] is None
        identity.use("alice", "oc-hand-laptop")

        # A submit that finishes the Task succeeds even if the lease changes under it.
        _publish_evidence(work, task["id"])
        faults["close"] = 1
        done = leases.submit_task(held["lease"]["token"], "Recovered")
        assert done["ok"] and done["task"]["status"] == "done"
        assert leases.task_lease(task["id"])["attempts"][0]["state"] == "succeeded"

        # An unclaimed reminder is withdrawn when its Task leaves the queue.
        waiting = _automatic(work, "Never claimed")
        leases.sweep()
        clock.advance(1801)
        assert leases.sweep()["unclaimed"] == 1
        work.archive_task(waiting["id"])
        leases.sweep()
        assert ("resolve_unclaimed", waiting["id"], None) in attention.calls

        # Untyped input and unprivileged callers are refused.
        for bad in ("false", 1, None):
            try:
                leases.set_dispatch_pause(bad)
            except ValueError:
                pass
            else:
                raise AssertionError(f"{bad!r} was accepted as a pause flag")
        assert leases.dispatch_status()["paused"] is False
        identity.use("bob", "oc-hand-bob", founder=False)
        try:
            leases.sweep()
        except PermissionError:
            pass
        else:
            raise AssertionError("a non-owner ran the dispatch sweep")
        assert leases.sweep_unattended()["ok"] is True

        # An evidenced non-pass attempt has a truthful first-class close. Partial
        # returns the Task for another attempt; blocked keeps it off the queue.
        evidenced = _automatic(work, "Truthful non-pass outcome")
        partial_hold = leases.claim_task(evidenced["id"], "pi")["work"]
        _publish_outcome(work, evidenced["id"], "PARTIAL")
        partial = leases.submit_task(
            partial_hold["lease"]["token"], "One criterion remains", outcome="partial",
        )
        assert partial["state"] == "partial" and partial["task_status"] == "ready"
        blocked_hold = leases.claim_task(evidenced["id"], "pi")["work"]
        _publish_outcome(work, evidenced["id"], "BLOCKED")
        blocked = leases.submit_task(
            blocked_hold["lease"]["token"], "External service unavailable", outcome="blocked",
        )
        assert blocked["state"] == "blocked" and blocked["task_status"] == "blocked"
        assert blocked["completion"]["declared_acceptance"] == "BLOCKED"

        # A holder who loses project access can no longer act on the lease.
        identity.use("alice", "oc-hand-laptop")
        another = work.create_task("Access withdrawn", project="demo", acceptance=["Work is complete"])["task"]
        token = leases.claim_task(another["id"], "codex")["work"]["lease"]["token"]
        faults["revoked_access"] = True
        for call in (lambda: leases.report_progress(token, "still here"),
                     lambda: leases.release_task(token, "leaving")):
            try:
                call()
            except PermissionError:
                pass
            else:
                raise AssertionError("a holder without project access acted on its lease")
        faults["revoked_access"] = False
        try:
            leases.release_task(token, "leaving", blocked="yes")
        except ValueError:
            pass
        else:
            raise AssertionError("a non-boolean blocked flag was accepted")


def check_sweeper() -> None:
    """The serving process sweeps on a clock only while dispatch is on."""

    import logging
    import threading
    from types import SimpleNamespace

    from oc_app.hosts.service.dispatch_sweeper import (
        start_dispatch_sweeper, sweep_interval_seconds,
    )

    # The first round fails on purpose; keep its expected traceback out of the output.
    logging.getLogger("oc_app.hosts.service.dispatch_sweeper").disabled = True

    assert sweep_interval_seconds(LeaseSettings(unclaimed_seconds=1800)) == 300
    assert sweep_interval_seconds(LeaseSettings(unclaimed_seconds=60)) == 30
    swept = threading.Event()
    calls: list[int] = []

    def sweep() -> dict:
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("a failed round must not stop the sweeper")
        swept.set()
        return {"ok": True}

    stop = threading.Event()
    active = SimpleNamespace(settings=LeaseSettings(), sweep_unattended=sweep)
    thread = start_dispatch_sweeper(active, interval=0.01, stop=stop)
    try:
        assert swept.wait(5), "the sweeper never ran a second round"
    finally:
        stop.set()
        thread.join(5)
    assert not thread.is_alive() and len(calls) >= 2


def main() -> int:
    check()
    check_recovery_and_boundaries()
    check_sweeper()
    print("Work leases: two Agents, three-step handoff, race, stop, resume and takeover pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
