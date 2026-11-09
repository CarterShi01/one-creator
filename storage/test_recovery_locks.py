"""Platform acceptance for the migration/offline-recovery lock."""

from __future__ import annotations

import multiprocessing
import os
import subprocess
import tempfile
import threading
import time
import unittest
from pathlib import Path

from storage.recovery_locks import maintenance_locks


def _hold_lock(path: str, ready) -> None:
    with maintenance_locks([path], timeout=2):
        ready.set()
        time.sleep(1)


@unittest.skipUnless(os.name == "nt", "real Windows locking semantics")
class WindowsMaintenanceLockTest(unittest.TestCase):
    def test_same_process_thread_honors_timeout(self) -> None:
        with tempfile.TemporaryDirectory(prefix="oc-windows-maintenance-") as temporary:
            lock = Path(temporary) / "thread.lock"
            ready, release = threading.Event(), threading.Event()

            def hold() -> None:
                with maintenance_locks([lock], timeout=2):
                    ready.set()
                    release.wait(5)

            thread = threading.Thread(target=hold)
            thread.start()
            self.assertTrue(ready.wait(5))
            try:
                with self.assertRaises(TimeoutError):
                    with maintenance_locks([lock], timeout=.1):
                        pass
            finally:
                release.set()
                thread.join(5)
            self.assertFalse(thread.is_alive())

    def test_lock_is_stable_ordered_and_cross_process(self) -> None:
        with tempfile.TemporaryDirectory(prefix="oc-windows-maintenance-") as temporary:
            first = Path(temporary) / "a.lock"
            second = Path(temporary) / "b.lock"
            with maintenance_locks([second, first]):
                pass
            self.assertEqual(first.read_bytes(), b"\0")
            self.assertEqual(second.read_bytes(), b"\0")

            context = multiprocessing.get_context("spawn")
            ready = context.Event()
            child = context.Process(target=_hold_lock, args=(str(first), ready))
            child.start()
            self.assertTrue(ready.wait(5), "child did not acquire its maintenance lock")
            try:
                with self.assertRaises(TimeoutError):
                    with maintenance_locks([first], timeout=.1):
                        pass
            finally:
                child.join(5)
                if child.is_alive():
                    child.terminate()
                    child.join()
            self.assertEqual(child.exitcode, 0)

    def test_junction_parent_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory(prefix="oc-windows-maintenance-") as temporary:
            root, outside = Path(temporary) / "root", Path(temporary) / "outside"
            root.mkdir()
            outside.mkdir()
            link = root / "escape"
            created = subprocess.run(
                ["cmd.exe", "/d", "/c", "mklink", "/J", str(link), str(outside)],
                capture_output=True,
                text=True,
                check=False,
            )
            if created.returncode:
                self.skipTest(created.stderr or created.stdout)
            with self.assertRaises(ValueError):
                with maintenance_locks([link / "database.lock"]):
                    pass


if __name__ == "__main__":
    multiprocessing.freeze_support()
    unittest.main()
