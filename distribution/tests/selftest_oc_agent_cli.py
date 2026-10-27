#!/usr/bin/env python3
"""Focused CLI checks for managed Agent launch argument normalization."""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


REPO_ROOT = Path(__file__).resolve().parents[2]
OC = REPO_ROOT / "distribution" / "cli" / "oc"


class OcAgentCliTests(unittest.TestCase):
    def test_codex_creates_by_default_and_resume_is_explicit(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fake_repo = root / "repo"
            package = fake_repo / "distribution" / "client"
            package.mkdir(parents=True)
            (fake_repo / "distribution" / "__init__.py").write_text("")
            (package / "__init__.py").write_text("")
            # The real launcher resolves every Agent through the shared catalog.
            # Keep the fake Provider, but do not replace that production contract
            # with a Codex-only stub or omit its repo-less payload dependencies.
            shutil.copy2(REPO_ROOT / "distribution/client/agent_catalog.py", package)
            (fake_repo / "hands").mkdir()
            shutil.copy2(REPO_ROOT / "hands/__init__.py", fake_repo / "hands")
            shutil.copytree(REPO_ROOT / "hands/adapters", fake_repo / "hands/adapters",
                            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
            capture = root / "arguments.json"
            (package / "omnigent_host.py").write_text(
                "import json, os, sys\n"
                "open(os.environ['OC_TEST_CAPTURE'], 'w').write(json.dumps(sys.argv[1:]))\n"
            )
            (package / "workspace_observation.py").write_text(
                "import sys\n"
                "print(sys.argv[sys.argv.index('--cwd') + 1])\n"
            )
            marker = fake_repo / "distribution" / ".gen" / "releases"
            marker.mkdir(parents=True)
            (marker / "claude-code.tar.gz").write_bytes(b"")

            environment = os.environ.copy()
            environment.update({
                "OC_REPO": str(fake_repo),
                "OC_CLIENT_HOME": str(root / "client"),
                "OC_OMNIGENT_INSTALL_STATE": str(
                    root / "client/installations/omnigent-host/user.json"
                ),
                "OC_OMNIGENT_HOST_CONFIG": str(
                    root / "client/components/omnigent-host/config.json"
                ),
                "OC_TEST_CAPTURE": str(capture),
            })
            result = subprocess.run(
                ["bash", str(OC), "agent", "codex", "resume", "session-1"],
                cwd=root,
                env=environment,
                text=True,
                capture_output=True,
                check=False,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(
                json.loads(capture.read_text()),
                [
                    "--state", str(root / "client/installations/omnigent-host/user.json"),
                    "--config", str(root / "client/components/omnigent-host/config.json"),
                    "--client-root", str(root / "client"),
                    "launch", "codex", "--resume", "session-1",
                ],
            )

            result = subprocess.run(
                ["bash", str(OC), "agent", "codex"],
                cwd=root,
                env=environment,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(
                json.loads(capture.read_text())[-4:],
                ["launch", "--workspace", str(root), "codex"],
            )

            observed = subprocess.run(
                ["bash", str(OC), "workspace", "observe"],
                cwd=root,
                env=environment,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(observed.returncode, 0, observed.stderr)
            self.assertEqual(observed.stdout.strip(), str(root))

            result = subprocess.run(
                ["bash", str(OC), "agent", "codex", "--resume"],
                cwd=root,
                env=environment,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(
                json.loads(capture.read_text())[-3:],
                ["launch", "codex", "--resume"],
            )

            result = subprocess.run(
                ["bash", str(OC), "agent", "codex", "--new"],
                cwd=root,
                env=environment,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(
                json.loads(capture.read_text())[-4:],
                ["launch", "--workspace", str(root), "codex"],
            )


if __name__ == "__main__":
    unittest.main()
