"""The runtime's platform checks are written down with what macOS does there.

See the "about" text of deployment/native/platform-ledger.json.
"""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

REPOSITORY = Path(__file__).resolve().parents[2]
LEDGER = REPOSITORY / "deployment" / "native" / "platform-ledger.json"

# What the desktop's local OC runs: the native runtime, the facade the client
# drives, and the local storage it writes through.  Tests are not scanned.
SCANNED = (
    "deployment/native/*.py",
    "deployment/portable.py",
    "desktop/runtime.py",
    "storage/files.py",
    "storage/runtime.py",
    "storage/activation.py",
    "storage/adapters/filesystem.py",
    "storage/providers/local/*.py",
)


class PlatformLedgerTest(unittest.TestCase):
    def test_every_platform_check_is_in_the_ledger_with_what_macos_does(self) -> None:
        ledger = json.loads(LEDGER.read_text(encoding="utf-8"))
        pattern = re.compile(ledger["pattern"])
        actual: dict[str, int] = {}
        for selection in SCANNED:
            for path in sorted(REPOSITORY.glob(selection)):
                if path.name.startswith("test_"):
                    continue
                found = len(pattern.findall(path.read_text(encoding="utf-8")))
                if found:
                    actual[path.relative_to(REPOSITORY).as_posix()] = found
        how = ("Update deployment/native/platform-ledger.json: set the count and say what macOS does "
               "there (or add a line to 'deferred').")
        for name, found in actual.items():
            self.assertIn(name, ledger["files"], f"{name} now asks which system it is on ({found} checks). {how}")
            self.assertEqual(ledger["files"][name]["checks"], found, f"{name}: its platform checks changed. {how}")
            self.assertGreaterEqual(len(ledger["files"][name].get("macos", "")), 20,
                                    f"{name}: the ledger must say what macOS does.")
        for name in ledger["files"]:
            self.assertIn(name, actual, f"{name} is in the ledger but no longer checks the system; remove its entry.")
        self.assertTrue(all(isinstance(line, str) and len(line) >= 20 for line in ledger["deferred"]))


if __name__ == "__main__":
    unittest.main()
