"""C6: the user explicitly upgrades a pinned Task to current Profile versions."""

import unittest
import tempfile
from copy import deepcopy

from oc_app.modules.team.api.types import ProfileGraphVersion
from oc_app.modules.work.application import WorkActor, WorkApplication
from oc_app.tests.check_work_planning import IdempotentMemoryStore, Team
from oc_app.tests.content_fixture import content_fixture


def version(revision="1"):
    return ProfileGraphVersion(
        graph_id="oc.runtime.fixture", node_id="profile-id", revision=revision,
        definition_digest="sha256:" + revision * 64,
        manifest_digest="sha256:" + revision * 64,
        generation_uuid="00000000-0000-4000-8000-00000000000" + revision,
        skill_node_ids=("skill-id",),
        reference="team/renamed-builder",
    ).to_dict()


def allocation():
    return {
        "state": "assigned",
        "assignments": [{
            "profile_ref": "team/builder", "responsibility": "Implement",
            "participation": "lead",
        }],
        "alternatives": ["team/architect"], "rationale": "Reviewed owner",
        "capability_gaps": [],
    }


def application(test):
    team = Team()
    team.profiles = deepcopy(Team.profiles)
    team.profiles["builder"]["graph_version"] = version()
    store = IdempotentMemoryStore()
    temporary = tempfile.TemporaryDirectory(prefix="oc-task-profile-upgrade-")
    test.addCleanup(temporary.cleanup)
    fixture = content_fixture(temporary.name)
    content = fixture.__enter__()
    test.addCleanup(fixture.__exit__, None, None, None)
    app = WorkApplication(
        store, actor=lambda: WorkActor("actor", allowed_projects=("demo",)),
        project_lookup=lambda slug: {"slug": slug}, context_storage=content.tasks, team=team,
    )
    return app, store, team


def published_task(app):
    task = app.create_task(
        "Implement", project="demo", allocation=allocation(), execution_mode="automatic",
        acceptance=["Implementation accepted"],
    )["task"]
    return app._publish_materials(task)


def digest_pin(generation, content):
    value = version(generation)
    value["profile_digest"] = "sha256:" + content * 64
    return value


class TaskProfileUpgradeTests(unittest.TestCase):
    def test_unrelated_release_keeps_execution_and_upgrade_is_a_noop(self):
        app, _, team = application(self)
        team.profiles["builder"]["graph_version"] = digest_pin("1", "a")
        task = published_task(app)
        team.profiles["builder"]["graph_version"] = digest_pin("2", "a")  # other Profile changed
        descriptor = app.task_execution(task["id"])
        self.assertEqual(descriptor["profile_versions"][0]["graph_version"], digest_pin("1", "a"))
        self.assertFalse(app.task_view(task["id"])["upgrade_required"])
        result = app.upgrade_task_profiles(task["id"], expected_revision=task["revision"])
        self.assertEqual(result["profiles"][0]["status"], "unchanged")

    def test_changed_profile_blocks_until_the_user_upgrades(self):
        app, _, team = application(self)
        team.profiles["builder"]["graph_version"] = digest_pin("1", "a")
        task = published_task(app)
        team.profiles["builder"]["graph_version"] = digest_pin("2", "b")
        with self.assertRaisesRegex(RuntimeError, "upgrade_required"):
            app.task_execution(task["id"])
        # The page shows 「换到成员的当前版本」 only now (R1-4).
        self.assertTrue(app.task_view(task["id"])["upgrade_required"])
        with self.assertRaises(ValueError):
            app.upgrade_task_profiles(task["id"], expected_revision="stale")
        result = app.upgrade_task_profiles(task["id"], expected_revision=task["revision"])
        self.assertEqual(result["profiles"][0]["status"], "upgraded")
        descriptor = app.task_execution(task["id"])
        self.assertEqual(descriptor["profile_versions"][0]["graph_version"], digest_pin("2", "b"))
        self.assertFalse(app.task_view(task["id"])["upgrade_required"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
