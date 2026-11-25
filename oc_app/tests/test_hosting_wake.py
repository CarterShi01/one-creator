"""Hosting wake (ADR 0173): what wakes a computer, what is published, who may connect."""

from __future__ import annotations

import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from contexture.core.principal import Principal

from oc_app.bootstrap.storage import storage_runtime
from oc_app.http_api.hosting_wake import HostingWakeHttpApplication
from oc_app.modules.work.adapters import ObjectDbLeaseRepository, ObjectDbWorkStore
from oc_app.modules.work.application import (
    HostingConnections, HostingWake, WakeTarget, WorkApplication, WorkLeaseApplication, wake_reason,
)
from oc_app.modules.work.policies.task_lease import LeaseSettings
from oc_app.platform.resource_changes import ChangePublisher, ResourceChange
from oc_app.tests.check_work_hosting import ANY_AGENT, MACHINE, OTHER
from oc_app.tests.check_work_leases import Attention, Clock, Identity
from oc_app.tests.content_fixture import content_fixture


def change(resource: str, identity: str, **scope) -> ResourceChange:
    return ResourceChange(resource, identity, 1, scope or None)


TARGET = WakeTarget("alice", "oc-hand-build", MACHINE, frozenset({"demo"}))


class WakeReasonTests(unittest.TestCase):
    def test_unattended_task_in_a_served_project_wakes(self) -> None:
        task = dict(origin="task", unattended=True, machine="")
        self.assertEqual(wake_reason(change("work", "7", project="demo", **task), TARGET), ("work", "7"))
        self.assertEqual(wake_reason(change("work", "7", project="", **task), TARGET), ("work", "7"))
        self.assertIsNone(wake_reason(change("work", "7", project="other", **task), TARGET))
        everything = WakeTarget("alice", "oc-hand-build", MACHINE, None)
        self.assertEqual(wake_reason(change("work", "7", project="other", **task), everything)[0], "work")

    def test_attended_or_elsewhere_pinned_tasks_do_not_wake(self) -> None:
        self.assertIsNone(wake_reason(change("work", "7", origin="task", project="demo",
                                             unattended=False, machine=""), TARGET))
        self.assertIsNone(wake_reason(change("work", "7", origin="task", project="demo",
                                             unattended=True, machine=OTHER), TARGET))
        self.assertIsNotNone(wake_reason(change("work", "7", origin="task", project="demo",
                                                unattended=True, machine=MACHINE), TARGET))

    def test_dispatch_resume_wakes_and_pause_does_not(self) -> None:
        self.assertEqual(wake_reason(change("work", "work://dispatch", origin="dispatch",
                                            project="", paused=False), TARGET)[0], "dispatch")
        self.assertIsNone(wake_reason(change("work", "project://demo", origin="dispatch",
                                             project="demo", paused=True), TARGET))

    def test_only_control_and_answers_for_its_own_leases_wake(self) -> None:
        mine = dict(origin="lease", project="demo", client_id="oc-hand-build", machine=MACHINE)
        for kind in ("control", "answer"):
            self.assertEqual(wake_reason(change("work", "7", change=kind, **mine), TARGET), ("lease", "7"))
        for kind in ("progress", "state", "claim", "question"):
            self.assertIsNone(wake_reason(change("work", "7", change=kind, **mine), TARGET))
        other = {**mine, "machine": OTHER}
        self.assertIsNone(wake_reason(change("work", "7", change="control", **other), TARGET))

    def test_other_resources_and_unscoped_changes_never_wake(self) -> None:
        self.assertIsNone(wake_reason(change("agent", "principal://alice", origin="task",
                                             unattended=True), TARGET))
        self.assertIsNone(wake_reason(change("work", "7"), TARGET))


class ConnectionRegistryTests(unittest.TestCase):
    def test_first_open_and_last_close_are_transitions(self) -> None:
        connections = HostingConnections()
        self.assertTrue(connections.opened("alice", "c", MACHINE))
        self.assertFalse(connections.opened("alice", "c", MACHINE))
        self.assertTrue(connections.connected("alice", "c", MACHINE))
        self.assertFalse(connections.closed("alice", "c", MACHINE))
        self.assertTrue(connections.closed("alice", "c", MACHINE))
        self.assertFalse(connections.connected("alice", "c", MACHINE))
        self.assertFalse(connections.closed("alice", "c", MACHINE))


class HandIdentity(Identity):
    def __init__(self) -> None:
        super().__init__()
        self.client, self.kind = "oc-hand-build", "hand"

    def credential(self) -> dict:
        return {"client_id": self.client, "label": self.client, "kind": self.kind}


class PublishedFactsTests(unittest.TestCase):
    """Liveness is silent; facts are published with what wake filters need (ADR 0173)."""

    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory(prefix="oc-hosting-wake-")
        self.addCleanup(directory.cleanup)
        content = content_fixture(directory.name)
        tasks = content.__enter__()
        self.addCleanup(content.__exit__, None, None, None)
        runtime = storage_runtime(Path(directory.name) / "oc.db")
        runtime.initialize()
        self.addCleanup(runtime.relational.close_pooled)
        self.published: list[ResourceChange] = []
        self.publisher = ChangePublisher()
        self.publisher.observe(self.published.append)
        self.clock, self.identity = Clock(), HandIdentity()
        self.work = WorkApplication(
            ObjectDbWorkStore(factory=runtime.relational), actor=self.identity.actor,
            project_lookup=lambda slug: {"slug": slug}, context_storage=tasks.tasks,
            changes=self.publisher,
        )
        self.connections = HostingConnections()
        self.leases = WorkLeaseApplication(
            self.work, ObjectDbLeaseRepository(factory=runtime.relational),
            actor=self.identity.actor, clock=self.clock, credential=self.identity.credential,
            settings=LeaseSettings(ttl_seconds=600), attention=Attention(),
            project_slugs=lambda: ("demo",), changes=self.publisher, hosting=self.connections,
        )
        self.wake = HostingWake(self.leases, self.connections)
        self.leases.register_agent("claude", "hosted", machine=MACHINE, machine_label="build",
                                   capacity=1, version="0.1.0", projects=["demo"])

    def kinds(self) -> list[tuple[str, str]]:
        found = [(item.resource, str((item.scope or {}).get("origin", ""))) for item in self.published]
        self.published.clear()
        return found

    def unattended(self, title: str) -> dict:
        return self.work.create_task(title, project="demo", execution_mode="automatic",
                                     allocation=ANY_AGENT, acceptance=[f"{title} done"],
                                     unattended=True)["task"]

    def test_polling_and_renewals_publish_nothing(self) -> None:
        self.kinds()
        for _ in range(5):
            self.clock.advance(31)
            self.assertIsNone(self.leases.next_task("claude", machine=MACHINE, slot=0)["work"])
        self.assertEqual(self.kinds(), [])
        self.unattended("Nightly checks")
        self.assertEqual(self.kinds()[-1], ("work", "task"))
        work = self.leases.next_task("claude", machine=MACHINE, slot=0)["work"]
        self.kinds()
        token = work["lease"]["token"]
        task_id = work["task"]["id"]
        before = self.leases.task_lease(task_id)["lease"]["expires_at"]
        for _ in range(8):  # the computer checks every 50 s, past the renewal point
            self.clock.advance(50)
            self.leases.check_lease(token)
        after = self.leases.task_lease(task_id)["lease"]["expires_at"]
        self.assertGreater(after, before)  # renewed ...
        self.assertEqual(self.kinds(), [])  # ... silently

    def test_task_and_lease_changes_carry_wake_scope(self) -> None:
        task = self.unattended("Nightly checks")
        scope = dict(self.published[-1].scope)
        self.assertEqual((scope["origin"], scope["project"], scope["unattended"], scope["machine"]),
                         ("task", "demo", True, ""))
        work = self.leases.next_task("claude", machine=MACHINE, slot=0)["work"]
        self.published.clear()
        self.identity.use("alice", "oc-person-browser")
        self.leases.control_task(task["id"], "pause", project="demo", note="wait")
        lease_changes = [dict(item.scope) for item in self.published
                         if item.scope and item.scope.get("origin") == "lease"]
        self.assertEqual(lease_changes[0]["change"], "control")
        self.assertEqual((lease_changes[0]["machine"], lease_changes[0]["client_id"]),
                         (MACHINE, "oc-hand-build"))
        target = WakeTarget("alice", "oc-hand-build", MACHINE, frozenset({"demo"}))
        self.assertTrue(any(wake_reason(item, target) == ("lease", str(task["id"]))
                            for item in self.published))
        self.assertTrue(work)

    def test_wake_connection_decides_online_and_publishes_only_transitions(self) -> None:
        self.kinds()
        target = self.wake.open(MACHINE)
        self.assertEqual(target.served, frozenset({"demo"}))
        self.assertEqual(self.kinds(), [("agent", "presence")])
        machines = self.leases.dispatch_status()["machines"]
        self.assertTrue(machines[0]["online"])
        self.assertEqual(self.wake.open(MACHINE), target)  # a second connection: no transition
        self.assertEqual(self.kinds(), [])
        self.wake.close(target)
        self.assertEqual(self.kinds(), [])
        self.wake.close(target)
        self.assertEqual(self.kinds(), [("agent", "presence")])
        # Offline at once, although it was seen moments ago: the connection decides.
        self.assertFalse(self.leases.dispatch_status()["machines"][0]["online"])

    def test_only_a_registered_hosting_credential_may_connect(self) -> None:
        with self.assertRaises(PermissionError):
            self.wake.open(OTHER)
        self.identity.kind = "app_session"
        with self.assertRaises(PermissionError):
            self.wake.open(MACHINE)


class FakeWake:
    def __init__(self) -> None:
        self.allowed, self.closed = True, []

    def open(self, machine):
        if not self.allowed:
            raise PermissionError("no")
        return TARGET

    def target(self, machine):
        if not self.allowed:
            raise PermissionError("no")
        return TARGET

    def close(self, target):
        self.closed.append(target)

    reason = staticmethod(HostingWake.reason)
    accepts = staticmethod(HostingWake.accepts)


class WakeStreamAdapterTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.publisher = ChangePublisher()
        self.principal = Principal(subject="alice", client_id="oc-hand-build",
                                   claims={"credential_kind": "hand"})
        self.signed_in = True

        async def authenticate(request):
            return self.principal if self.signed_in else None

        self.wake = FakeWake()
        self.app = HostingWakeHttpApplication(authenticate, self.publisher, self.wake,
                                              heartbeat_seconds=.01)

    async def asyncTearDown(self) -> None:
        self.publisher.close()

    async def call(self, path: str = "/v1/work/hosting/wake?machine=machine://build-01"):
        sent = []

        async def receive():
            return {"type": "http.request", "body": b"", "more_body": False}

        async def send(message):
            sent.append(message)

        base, _, query = path.partition("?")
        await self.app.try_handle({"type": "http", "method": "GET", "path": base,
                                   "query_string": query.encode(), "headers": []}, receive, send)
        return sent[0]["status"]

    async def test_refusals_before_streaming(self) -> None:
        self.signed_in = False
        self.assertEqual(await self.call(), 401)
        self.signed_in, self.wake.allowed = True, False
        self.assertEqual(await self.call(), 403)

    async def test_frames_carry_only_reason_and_id_and_revocation_resets(self) -> None:
        frames = self.app._events(None, self.principal, MACHINE, TARGET)
        self.assertEqual((await anext(frames))["event"], "ready")
        self.publisher.publish("work", "9", scope={"origin": "task", "project": "other",
                                                   "unattended": True, "machine": ""})
        self.publisher.publish("work", "8", scope={"origin": "task", "project": "demo",
                                                   "unattended": True, "machine": ""})
        frame = await anext(frames)
        self.assertEqual((frame["event"], json.loads(frame["data"])),
                         ("wake", {"reason": "work", "id": "8", "sequence": 1}))
        self.wake.allowed = False
        frame = await anext(frames)
        self.assertEqual((frame["event"], json.loads(frame["data"])["reason"]),
                         ("reset", "authorization_changed"))
        with self.assertRaises(StopAsyncIteration):
            await anext(frames)
        await asyncio.sleep(0)
        self.assertEqual(self.wake.closed, [TARGET])


if __name__ == "__main__":
    unittest.main()
