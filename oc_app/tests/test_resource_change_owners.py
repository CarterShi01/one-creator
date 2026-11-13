"""Committed owner writes, not HTTP/storage interception, produce changes."""

import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from oc_app.bootstrap.storage import storage_runtime
from oc_app.modules.message import BoundMessageSink, MessageActor, MessageApplication, ObjectDbMessageRepository
from oc_app.modules.project.adapters import ObjectDbProjectRepository
from oc_app.modules.project.adapters.objectdb_repository import ProjectConflictError
from oc_app.modules.project.application import ProjectApplication
from oc_app.modules.work.application import WorkActor, WorkApplication
from oc_app.platform.resource_changes import ChangePublisher, StreamResyncRequired
from oc_app.tests.check_work import MemoryStore


class OwnerChangeTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.directory = TemporaryDirectory(prefix="oc-change-owners-")
        self.path = Path(self.directory.name) / "oc.db"
        storage_runtime(self.path).initialize()
        self.publisher = ChangePublisher()
        self.subscription = self.publisher.subscribe()
        self.messages = MessageApplication(
            ObjectDbMessageRepository(self.path), actor=lambda: MessageActor("alice"),
            clock=lambda: "2026-11-12T12:00:00Z", principal_exists=lambda ref: True,
            changes=self.publisher,
        )
        self.sink = BoundMessageSink(self.messages, "automation.prefect", lambda: "principal://alice")

    async def asyncTearDown(self):
        self.subscription.close()
        self.publisher.close()
        self.directory.cleanup()

    def publish(self):
        return self.sink.publish(
            source_event_key="completed:1", message_type="automation.attempt.completed",
            summary="Completed", occurred_at="2026-11-12T11:00:00Z",
        )

    async def next(self, resource, identity):
        event = await asyncio.wait_for(anext(self.subscription), 1)
        self.assertEqual((event.resource, event.resource_id), (resource, identity))
        return event

    async def test_message_publish_disposition_and_resolve_but_not_replay(self):
        created = self.publish()
        identity = created["message"]["ref"]
        await self.next("message", identity)
        self.assertFalse(self.publish()["created"])
        self.assertEqual(self.publisher._ordinal, 1)
        self.messages.mark_read(identity, 0, "read-1")
        await self.next("message", identity)
        self.messages.mark_read(identity, 0, "read-1")
        self.assertEqual(self.publisher._ordinal, 2)
        self.messages.resolve("automation.prefect", "completed:1")
        await self.next("message", identity)
        self.messages.resolve("automation.prefect", "completed:1")
        self.assertEqual(self.publisher._ordinal, 3)

    async def test_message_event_precedes_notification_fanout(self):
        observed = []
        self.messages.notification_observer = lambda message: observed.append(self.publisher._ordinal)
        self.publish()
        self.assertEqual(observed, [1])

    async def test_failed_publication_never_turns_a_commit_into_a_failed_write(self):
        with patch.object(self.publisher, "publish", side_effect=RuntimeError("not logged")):
            with self.assertLogs("oc.resource-changes", level="ERROR") as logged:
                result = self.publish()
        self.assertTrue(result["created"])
        self.assertEqual(self.messages.get_message(result["message"]["ref"])["message"]["summary"], "Completed")
        self.assertNotIn("not logged", str(logged.output))
        with self.assertRaises(StreamResyncRequired):
            await anext(self.subscription)

    async def test_work_create_update_comment_move_and_archive(self):
        work = WorkApplication(MemoryStore(), actor=lambda: WorkActor("alice", founder=True),
                               changes=self.publisher)
        task = work.create_task("Inspect")["task"]
        identity = str(task["id"])
        await self.next("work", identity)
        work.update_task(identity, title="Inspect again")
        await self.next("work", identity)
        work.add_comment(identity, "Reviewed")
        await self.next("work", identity)
        work.move_task(identity, "running")
        await self.next("work", identity)
        work.move_task(identity, "done")
        await self.next("work", identity)
        work.archive_task(identity)
        await self.next("work", identity)
        self.assertEqual(self.publisher._ordinal, 6)

    async def test_project_commit_and_failed_cas(self):
        projects = ProjectApplication(ObjectDbProjectRepository(self.path), changes=self.publisher)
        projects.upsert_project(slug="demo", title="Demo", description="A test project.")
        await self.next("project", "project://demo")
        with self.assertRaises(ProjectConflictError):
            projects.revise_project(slug="demo", title="Stale", expected_revision=0)
        self.assertEqual(self.publisher._ordinal, 1)
        projects.revise_project(slug="demo", title="Updated", expected_revision=1)
        await self.next("project", "project://demo")


if __name__ == "__main__":
    unittest.main()
