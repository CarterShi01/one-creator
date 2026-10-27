#!/usr/bin/env python3
"""A part-way enablement stays recorded, so OC still owns what it installed."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


REPO_ROOT = Path(__file__).resolve().parents[2]
OC = REPO_ROOT / "distribution" / "cli" / "oc"


class ResidentReceiptTests(unittest.TestCase):
    def _environment(self, root: Path, *, exit_code: int) -> dict[str, str]:
        fake_repo = root / "repo"
        package = fake_repo / "distribution" / "client"
        package.mkdir(parents=True)
        (fake_repo / "distribution" / "__init__.py").write_text("")
        (package / "__init__.py").write_text("")
        # Install writes the receipt before pairing and linking, so the failure
        # under test is a later step reporting non-zero with a receipt on disk.
        (package / "omnigent_host.py").write_text(
            "import sys\n"
            f"sys.exit({exit_code})\n"
        )
        state = root / "client/installations/omnigent-host/user.json"
        state.parent.mkdir(parents=True)
        state.write_text(json.dumps({
            "schema": "oc.omnigent-host-install/1",
            "component": "omnigent-host",
            "activation": "enabled",
        }))
        environment = os.environ.copy()
        environment.update({
            "HOME": str(root),
            "OC_REPO": str(fake_repo),
            "OC_CLIENT_HOME": str(root / "client"),
            "OC_OMNIGENT_INSTALL_STATE": str(state),
            "OC_OMNIGENT_HOST_CONFIG": str(root / "client/components/omnigent-host/config.json"),
        })
        return environment

    def _desired(self, root: Path) -> str | None:
        path = root / ".oc/client/desired.json"
        if not path.exists():
            return None
        return json.loads(path.read_text()).get("components", {}).get("omnigent-host")

    def _connect(self, *, exit_code: int) -> tuple[int, str | None]:
        with tempfile.TemporaryDirectory(prefix="oc-resident-receipt-") as directory:
            root = Path(directory)
            result = subprocess.run(
                ["bash", str(OC), "connect", "--server", "https://runtime.test",
                 "--machine", "machine://desktop-test"],
                cwd=root, env=self._environment(root, exit_code=exit_code),
                text=True, capture_output=True, check=False,
            )
            return result.returncode, self._desired(root)

    def test_a_failed_link_still_records_the_installed_component(self) -> None:
        """The OC Machine link is the last step; losing the receipt with it left
        an installed, service-enabled Host reading as an unmanaged install."""
        returncode, desired = self._connect(exit_code=1)
        self.assertNotEqual(returncode, 0, "a failed enablement must not report success")
        self.assertEqual(desired, "present")

    def test_nothing_is_recorded_without_a_receipt(self) -> None:
        with tempfile.TemporaryDirectory(prefix="oc-resident-receipt-") as directory:
            root = Path(directory)
            environment = self._environment(root, exit_code=1)
            Path(environment["OC_OMNIGENT_INSTALL_STATE"]).unlink()
            result = subprocess.run(
                ["bash", str(OC), "connect", "--server", "https://runtime.test"],
                cwd=root, env=environment, text=True, capture_output=True, check=False,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIsNone(self._desired(root))


if __name__ == "__main__":
    unittest.main()
