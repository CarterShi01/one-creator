"""Opt-in P4 operator smoke against pinned original OV and loopback models."""

import os
from pathlib import Path
import tempfile
import unittest

from storage.files import FileStore
from .config import OpenVikingConfig
from .fixture_models import FixtureModels
from .operations import OperationBlocked, health, inventory, status, transfer
from .store import OpenVikingStore
from .test_live import LiveRuntime, ROOT


@unittest.skipUnless(os.environ.get("OC_OPENVIKING_LIVE") == "1", "explicit live opt-in required")
class LiveOperationsTests(unittest.TestCase):
    def test_operator_copy_resume_and_verify(self):
        with tempfile.TemporaryDirectory(prefix="oc-ov-ops-", dir="/tmp") as temporary:
            root = Path(temporary)
            with FixtureModels() as models:
                runtime = LiveRuntime(models, root)
                try:
                    runtime.start()
                    runtime.provision()
                    config = OpenVikingConfig(runtime.endpoint, runtime.key, ROOT,
                                              root / "providers/openviking/coordination")
                    self.assertTrue(health(config)["ready"])
                    self.assertEqual(inventory(root)["files"], [])
                    transfer(root, config, mode="fresh")
                    sources = {
                        "durable/git/desk": "content/desk",
                        "durable/git/global/memory": "content/memory/global",
                        "durable/git/projects/demo/memory": "content/memory/projects/demo",
                        "durable/git/projects/demo/tasks/t1/context": "content/memory/projects/demo/tasks/t1/context",
                        "durable/git/projects/demo/notes": "content/projects/demo/notes",
                        "durable/git/projects/demo/resources": "content/projects/demo/resources",
                        "durable/git/goals/ship-release": "content/goals/ship-release/context",
                    }
                    payload = bytes(range(256)) + b"\x00\xff\r\nraw\r\n"
                    for name in sources:
                        files = FileStore(root / name)
                        files.write("nested/binary", payload)
                        files.write("zero.bin", b"")
                        (root / name / "empty/deep").mkdir(parents=True)
                    # Entirely empty scopes must survive, not only descendants
                    # of a scope that happens to contain a file.
                    (root / "durable/git/goals/empty-goal").mkdir()
                    plan = inventory(root)
                    self.assertEqual(len(plan["source_counts"]), 7)
                    with self.assertRaises(OperationBlocked):
                        transfer(root, config, mode="fresh")
                    self.assertEqual(transfer(root, config, mode="copy")["copied"], 14)
                    self.assertEqual(transfer(root, config, mode="copy")["same_hash"], 14)
                    self.assertEqual(transfer(root, config, verify_only=True)["verified"], 14)
                    store = OpenVikingStore(config)
                    for source, target in sources.items():
                        self.assertEqual((root / source / "nested/binary").read_bytes(), payload)
                        self.assertEqual(store.read(target + "/nested/binary")["data"], payload)
                        self.assertEqual(store.read(target + "/zero.bin")["data"], b"")
                        self.assertEqual(store.stat(target + "/empty/deep", hash_content=False)["kind"], "directory")
                    self.assertEqual(store.stat("content/goals/empty-goal/context", hash_content=False)["kind"], "directory")
                    self.assertEqual(inventory(root), plan)
                    self.assertFalse(status(config)["pending"])
                    self.assertEqual(models.errors, [])
                finally:
                    runtime.close()


if __name__ == "__main__":
    unittest.main()