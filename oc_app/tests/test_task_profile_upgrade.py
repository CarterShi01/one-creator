"""C6: the user explicitly upgrades a pinned Task to current Profile versions."""

import unittest

from oc_app.tests.test_work_graph_versions import application, published_task, version


def digest_pin(generation, content):
    value = version(generation)
    value["profile_digest"] = "sha256:" + content * 64
    return value


class TaskProfileUpgradeTests(unittest.TestCase):
    def test_unrelated_release_keeps_execution_and_upgrade_is_a_noop(self):
        app, _, team = application()
        team.profiles["builder"]["graph_version"] = digest_pin("1", "a")
        task = published_task(app)
        team.profiles["builder"]["graph_version"] = digest_pin("2", "a")  # other Profile changed
        descriptor = app.task_execution("demo", task["id"])
        self.assertEqual(descriptor["profile_versions"][0]["graph_version"], digest_pin("1", "a"))
        result = app.upgrade_task_profiles("demo", task["id"], expected_revision=task["revision"])
        self.assertEqual(result["profiles"][0]["status"], "unchanged")

    def test_changed_profile_blocks_until_the_user_upgrades(self):
        app, _, team = application()
        team.profiles["builder"]["graph_version"] = digest_pin("1", "a")
        task = published_task(app)
        team.profiles["builder"]["graph_version"] = digest_pin("2", "b")
        with self.assertRaisesRegex(RuntimeError, "upgrade_required"):
            app.task_execution("demo", task["id"])
        with self.assertRaises(ValueError):
            app.upgrade_task_profiles("demo", task["id"], expected_revision="stale")
        result = app.upgrade_task_profiles("demo", task["id"], expected_revision=task["revision"])
        self.assertEqual(result["profiles"][0]["status"], "upgraded")
        descriptor = app.task_execution("demo", task["id"])
        self.assertEqual(descriptor["profile_versions"][0]["graph_version"], digest_pin("2", "b"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
