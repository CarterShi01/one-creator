"""Real ordinary-folder observation, without importing Project metadata."""

import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from oc_app.modules.space.application.watcher import SpaceChangeWatcher
from oc_app.platform.resource_changes import ChangePublisher, ChangeSourceUnavailable, StreamResyncRequired


class SpaceWatcherTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.directory = TemporaryDirectory(prefix="oc-space-watch-")
        self.root = Path(self.directory.name).resolve()
        self.publisher = ChangePublisher()
        self.watcher = SpaceChangeWatcher(str(self.root), self.publisher)

    async def asyncTearDown(self):
        self.publisher.close()
        self.directory.cleanup()

    async def test_real_external_file_write_arrives_without_a_business_action(self):
        resource = self.root / "projects" / "demo" / "resources" / "note.md"
        resource.parent.mkdir(parents=True)
        async with self.watcher.lifespan():
            async with self.publisher.subscribe() as subscription:
                resource.write_text("external edit")
                async with asyncio.timeout(2):
                    while True:
                        event = await anext(subscription)
                        if event.resource_id == "projects/demo/resources/note.md":
                            break
                self.assertEqual(event.resource, "space")
                card = resource.parent.parent / "project.md"
                card.write_text("---\ntitle: Not automatically imported\n---\n")
                async with asyncio.timeout(2):
                    while True:
                        event = await anext(subscription)
                        if event.resource_id.endswith("project.md"):
                            break
                self.assertEqual(card.read_text(), "---\ntitle: Not automatically imported\n---\n")
        self.assertFalse(self.publisher.available)

    async def test_internal_hidden_unaccepted_team_names_and_work_scope(self):
        async with self.publisher.subscribe() as subscription:
            self.watcher.changed(str(self.root / ".oc" / "history" / "secret.json"))
            self.watcher.changed(str(self.root.parent / "elsewhere"))
            self.assertEqual(self.publisher._ordinal, 0)
            self.watcher.changed(str(self.root / "team" / "not-accepted" / "private-name.yaml"))
            event = await anext(subscription)
            self.assertEqual((event.resource, event.resource_id), ("space", "team"))
            self.watcher.changed(str(self.root / "work" / "123" / "findings.md"))
            self.assertEqual((await anext(subscription)).resource_id, "work/123/findings.md")
            event = await anext(subscription)
            self.assertEqual((event.resource, event.resource_id), ("work", "123"))

    async def test_symlinks_are_not_observation_authority(self):
        project = self.root / "projects" / "demo"
        project.mkdir(parents=True)
        (project / "resources").symlink_to(self.root.parent, target_is_directory=True)
        self.watcher.changed(str(project / "resources" / "private.md"))
        self.assertEqual(self.publisher._ordinal, 0)

    async def test_source_failure_requires_polling_until_recovered(self):
        subscription = self.publisher.subscribe()
        self.publisher.set_source_available("space", False)
        with self.assertRaises(StreamResyncRequired) as caught:
            await anext(subscription)
        self.assertEqual(caught.exception.reason, "source_unavailable")
        with self.assertRaises(ChangeSourceUnavailable):
            self.publisher.subscribe()
        # Business receipts remain usable even when observation is unavailable.
        self.publisher.publish("project", "project://demo")
        self.publisher.set_source_available("space", True)
        async with self.publisher.subscribe() as recovered:
            self.publisher.publish("project", "project://demo")
            self.assertEqual((await anext(recovered)).resource_id, "project://demo")


if __name__ == "__main__":
    unittest.main()
